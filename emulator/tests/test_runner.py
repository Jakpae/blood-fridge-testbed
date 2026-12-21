import json

import numpy as np
import pandas as pd
import pytest

from emulator.keys import KeyStore, keygen_lines
from emulator.publishers import CollectPublisher
from emulator.runner import TELE_PERIOD_S, Clock, VirtualFridge, run
from emulator.scenario import AttackSpec, build_scenario
from emulator.state import BootCounter

from spec_verifier import SpecVerifier

T0 = 1_797_724_800_000  # 2026-12-20T00:00Z
IDS = [f"lab01/fr0{f}/{n}" for f in (1, 2) for n in ("pwr", "env", "gt")]


@pytest.fixture
def keyfile(tmp_path):
    f = tmp_path / "keys.env"
    f.write_text("\n".join(keygen_lines(IDS)), encoding="utf-8")
    return f


def play(keyfile, state_dir, n_min=30, attack=None, fridges=1):
    keys, boots = KeyStore(keyfile), BootCounter(state_dir)
    fs = []
    for i in range(fridges):
        df = build_scenario(n_min, seed=10 + i, attack=attack if i == 0 else None)
        fs.append(VirtualFridge("lab01", f"fr0{i + 1}", df, keys, boots, seed=i))
    pub = CollectPublisher()
    run(fs, pub, T0, speed=0, log=None)
    return fs, pub.messages, keys


def tele(messages):
    return [m for m in messages if m.topic.endswith("/tele")]


def test_all_messages_pass_spec(keyfile, tmp_path):
    fs, msgs, keys = play(keyfile, tmp_path, fridges=2)
    v = SpecVerifier({n: keys.get(n) for n in IDS})
    verdicts = [v.check(m.topic, m.payload, json.loads(json.loads(m.payload)["body"])["ts"]) for m in tele(msgs)]
    assert verdicts and set(verdicts) == {"ok"}
    assert len(verdicts) == 2 * 3 * 30 * (60 // TELE_PERIOD_S)


def test_status_retained_and_offline_at_end(keyfile, tmp_path):
    _, msgs, _ = play(keyfile, tmp_path, n_min=2)
    st = [m for m in msgs if m.topic.endswith("/status")]
    assert all(m.retain for m in st)
    assert json.loads(st[0].payload)["online"] is True
    assert json.loads(st[-1].payload) == {"online": False}


def bodies(msgs, node):
    return [json.loads(json.loads(m.payload)["body"]) for m in tele(msgs) if f"/{node}/" in m.topic]


def test_ts_grid_seq_and_boot(keyfile, tmp_path):
    _, msgs, _ = play(keyfile, tmp_path, n_min=3)
    b = bodies(msgs, "env")
    assert [x["ts"] for x in b] == [T0 + 10_000 * k for k in range(18)]
    assert [x["seq"] for x in b] == list(range(18))
    assert {x["boot"] for x in b} == {1}
    _, msgs2, _ = play(keyfile, tmp_path, n_min=1)   # 다시 시작하면 boot가 늘어난다
    assert {x["boot"] for x in bodies(msgs2, "env")} == {2}


def test_minute_means_match_scenario(keyfile, tmp_path):
    fs, msgs, _ = play(keyfile, tmp_path, n_min=20)
    df = fs[0].df
    rows = [{"ts": x["ts"], **x["v"]} for x in bodies(msgs, "env")]
    got = pd.DataFrame(rows).assign(minute=lambda d: (d.ts - T0) // 60_000).groupby("minute")["T"].mean()
    np.testing.assert_allclose(got.to_numpy(), df["T_rep"].to_numpy()[:20], atol=0.006)
    rows = [{"ts": x["ts"], **x["v"]} for x in bodies(msgs, "pwr")]
    got = pd.DataFrame(rows).assign(minute=lambda d: (d.ts - T0) // 60_000).groupby("minute")["W"].mean()
    np.testing.assert_allclose(got.to_numpy(), df["W"].to_numpy()[:20], atol=0.06)


def test_missing_attack_omits_T_and_gt_labels(keyfile, tmp_path):
    _, msgs, _ = play(keyfile, tmp_path, n_min=30, attack=AttackSpec("missing", 10, 5))
    env = bodies(msgs, "env")
    minute = lambda x: (x["ts"] - T0) // 60_000
    assert all("T" not in x["v"] for x in env if 10 <= minute(x) < 15)
    assert all("T" in x["v"] for x in env if not 10 <= minute(x) < 15)
    gt = bodies(msgs, "gt")
    assert {x["v"]["attack"] for x in gt if 10 <= minute(x) < 15} == {"missing"}
    assert {x["v"]["attack"] for x in gt if minute(x) >= 15} == {None}


def test_clock_speed():
    slept = []
    now = [0.0]
    c = Clock(T0, speed=60, sleep=lambda s: (slept.append(s), now.__setitem__(0, now[0] + s)), now=lambda: now[0])
    c.wait_until(T0 + 60_000)        # 시뮬레이션 1분 = 벽시계 1초
    assert slept == [pytest.approx(1.0)]
    c0 = Clock(T0, speed=0, sleep=lambda s: slept.append(s))
    c0.wait_until(T0 + 10**9)
    assert len(slept) == 1


def test_default_start_is_next_minute():
    from datetime import datetime, timezone

    from emulator.__main__ import parse_start

    at = lambda s: datetime(2026, 12, 20, 9, 34, s, tzinfo=timezone.utc)
    assert parse_start(None, now=at(45)) == datetime(2026, 12, 20, 9, 35, tzinfo=timezone.utc)
    # 5초 안에 경계가 오면 그다음 분 (시나리오 생성·접속 시간 확보)
    assert parse_start(None, now=at(57)) == datetime(2026, 12, 20, 9, 36, tzinfo=timezone.utc)


def test_wall_clock_aligns_ts_with_utc(keyfile, tmp_path):
    """:45에 시작해도 :00 표본은 :00에 나가야 한다 (#14 리뷰: 45초 늦어져 stale)."""
    t = {"now": 1_797_811_200.0 - 15}           # 정각 분 15초 전 (=:45)
    sent_at = []

    def sleep(dt):
        t["now"] += dt + 0.01                     # 접속·처리 지연 10 ms

    class Pub(CollectPublisher):
        def publish(self, msg):
            if msg.topic.endswith("/tele"):
                sent_at.append((json.loads(json.loads(msg.payload)["body"])["ts"], t["now"]))
            super().publish(msg)

    t0 = 1_797_811_200_000
    fr = VirtualFridge("lab01", "fr01", build_scenario(2, seed=1), KeyStore(keyfile), BootCounter(tmp_path))
    clock = Clock(t0, 1, sleep=sleep, wall=True, epoch=lambda: t["now"])
    run([fr], Pub(), t0, 1, log=None, clock=clock)
    assert sent_at and all(abs(wall - ts / 1000) < 0.1 for ts, wall in sent_at)


def test_wall_clock_skips_samples_already_past(keyfile, tmp_path):
    t0 = 1_797_811_200_000
    now = t0 / 1000 + 25                          # 접속이 25초 늦어짐
    fr = VirtualFridge("lab01", "fr01", build_scenario(1, seed=1), KeyStore(keyfile), BootCounter(tmp_path))
    pub = CollectPublisher()
    clock = Clock(t0, 1, sleep=lambda dt: None, wall=True, epoch=lambda: now)
    run([fr], pub, t0, 1, log=None, clock=clock)
    ts = sorted({json.loads(json.loads(m.payload)["body"])["ts"] for m in pub.messages if m.topic.endswith("/tele")})
    assert clock.skipped == 2 and ts[0] == t0 + 20_000   # :00, :10은 건너뛰고 :20부터


def test_max_speed_syncs_every_minute(keyfile, tmp_path):
    """최대 속도에서 1분마다 sync()를 불러 노드별 연결의 진행 차이를 묶는다 (#14·#17 리뷰)."""
    class Pub(CollectPublisher):
        syncs = []

        def sync(self):
            self.syncs.append(len(self.messages))

    fr = VirtualFridge("lab01", "fr01", build_scenario(5, seed=1), KeyStore(keyfile), BootCounter(tmp_path))
    pub = Pub()
    run([fr], pub, T0, speed=0, log=None)
    assert len(pub.syncs) == 5
    per_min = 3 * 6                                    # pwr, env, gt × 10초 6틱
    assert pub.syncs[:2] == [1 * per_min + 3, 2 * per_min + 3]   # 앞의 3은 시작 status


# ---------------------------------------------------------------- 분 안 변동 (intra="interp", #68 리뷰)
def test_intra_minute_keeps_minute_mean():
    from emulator.runner import intra_minute
    x = np.array([4.0, 4.5, np.nan, 3.0, 3.2])
    y = intra_minute(x)
    np.testing.assert_allclose(np.nanmean(y, axis=1)[[0, 1, 3, 4]], x[[0, 1, 3, 4]], atol=1e-12)
    assert np.isnan(y[2]).all()
    assert np.ptp(y[1]) > 0                      # 분 안에서 값이 변한다
    z = intra_minute(x, np.random.default_rng(0), sigma=0.1)
    np.testing.assert_allclose(np.nanmean(z, axis=1)[[0, 1, 3, 4]], x[[0, 1, 3, 4]], atol=1e-12)
    assert np.ptp(z[0]) > 0                      # 잡음은 평평한 분에도 변동을 준다


def _minute_means(msgs, node, field, drop_first=False):
    rows = [{"ts": x["ts"], **x["v"]} for x in bodies(msgs, node)]
    d = pd.DataFrame(rows).assign(minute=lambda d: (d.ts - T0) // 60_000, slot=lambda d: (d.ts - T0) // 10_000 % 6)
    if drop_first:
        d = d[d.slot != 0]                       # 매분 첫 10초 표본을 잃은 경우
    return d.groupby("minute")[field].mean().to_numpy()


@pytest.mark.parametrize("noise", [0.0, 1.0])
def test_interp_mode_minute_means_match_but_partial_loss_differs(keyfile, tmp_path, noise):
    keys, boots = KeyStore(keyfile), BootCounter(tmp_path)
    df = build_scenario(60, seed=10)
    fr = VirtualFridge("lab01", "fr01", df, keys, boots, intra="interp", noise=noise)
    pub = CollectPublisher()
    run([fr], pub, T0, speed=0, log=None)
    msgs = pub.messages
    np.testing.assert_allclose(_minute_means(msgs, "env", "T"), df["T_rep"].to_numpy(), atol=0.006)
    np.testing.assert_allclose(_minute_means(msgs, "pwr", "W"), df["W"].to_numpy(), atol=0.06 + 0.5 * noise)
    lost = np.abs(_minute_means(msgs, "env", "T", drop_first=True) - df["T_rep"].to_numpy())
    assert lost.max() > 0.01                     # 일부 표본을 잃으면 분 평균이 달라진다
    v = SpecVerifier({n: keys.get(n) for n in IDS[:3]})
    assert {v.check(m.topic, m.payload, json.loads(json.loads(m.payload)["body"])["ts"]) for m in tele(msgs)} == {"ok"}


def test_hold_mode_partial_loss_keeps_minute_mean(keyfile, tmp_path):
    _, msgs, _ = play(keyfile, tmp_path, n_min=20)
    df = build_scenario(20, seed=10)
    np.testing.assert_allclose(_minute_means(msgs, "env", "T", drop_first=True), df["T_rep"].to_numpy(), atol=0.006)


@pytest.mark.parametrize("noise", [0.0, 1.0])
@pytest.mark.parametrize("kind", ["offset", "spike", "drift", "multi", "defrost_freeze", "defrost_replay",
                                  "compoff_replay", "missing"])
def test_interp_does_not_leak_attack_into_normal_samples(keyfile, tmp_path, kind, noise):
    """위조되지 않은 분의 10초 표본은 같은 시드의 정상 재생과 표본까지 같다 (#100)."""
    start, n = 1445, 1500                        # replay 계열은 하루(1440분) 뒤부터 시작할 수 있다
    keys, boots = KeyStore(keyfile), BootCounter(tmp_path)
    attack = AttackSpec(kind, start, length=30)
    dfs = [build_scenario(n, seed=10, attack=a) for a in (attack, None)]
    hit, ref = (VirtualFridge("lab01", "fr01", d, keys, boots, intra="interp", noise=noise)._ticks for d in dfs)
    normal = dfs[0]["label"].to_numpy() == 0
    assert normal[:start].all() and not normal.all()
    # 설비를 실제로 조작하면 시작 뒤 전력이 달라지므로 W, Ta는 공격 전만 비교한다
    for k in ("T", "P"):
        np.testing.assert_array_equal(hit[k][normal], ref[k][normal])
    for k in ("W", "Ta"):
        np.testing.assert_array_equal(hit[k][:start], ref[k][:start])
    # 분 평균은 공격 구간을 포함해 시나리오 값과 같다
    for k in ("T", "P"):
        x = dfs[0][f"{k}_rep"].to_numpy()
        ok = ~np.isnan(x)
        np.testing.assert_allclose(hit[k][ok].mean(axis=1), x[ok], atol=1e-9)
        assert np.isnan(hit[k][~ok]).all()


def test_noise_needs_interp(keyfile, tmp_path):
    keys, boots = KeyStore(keyfile), BootCounter(tmp_path)
    with pytest.raises(ValueError):
        VirtualFridge("lab01", "fr01", build_scenario(5, seed=1), keys, boots, noise=1.0)
    with pytest.raises(ValueError):
        VirtualFridge("lab01", "fr01", build_scenario(5, seed=1), keys, boots, intra="smooth")
