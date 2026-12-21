"""전력 채널 두절 경보 power_lost (#82)."""
import json

import pandas as pd
import pytest

from detection.engine import POWER_LOST_MIN, PowerWatch
from detection.evaluate import evaluate
from detection.integrity import verify
from detection.service import DetectorService, Signer
from emulator.keys import KeyStore, keygen_lines
from emulator.publishers import CollectPublisher
from emulator.runner import VirtualFridge, run
from emulator.scenario import build_scenario
from emulator.state import BootCounter

T0 = 1_797_724_800_000
IDS = [f"lab01/fr01/{n}" for n in ("pwr", "env", "gt", "det")]
MIN = 60_000


def test_power_watch_sequence():
    w = PowerWatch(3)
    seq = [True, False, False, True, False, False, False, False, True, True]   # True = W 있음
    got = [w.step(i * MIN, x) for i, x in enumerate(seq)]
    assert got == [None, None, None, None, None, None, "start", None, "end", None]   # 2분 끊김은 경보 없음
    w = PowerWatch(3)
    for i in range(2):
        w.step(i * MIN, False)
    assert w.step(2 * MIN, False, outage=True) is None and w.run == 2   # 탐지기가 꺼져 있던 분은 세지 않는다
    assert w.step(3 * MIN, False) == "start" and w.onset_ts == 0
    with pytest.raises(ValueError):
        PowerWatch(0)


def _watch(has_w, w=None):
    w = w or PowerWatch()
    return [(i, ev, w.event(ev)["onset_ts"] // MIN) for i, x in enumerate(has_w) if (ev := w.step(i * MIN, x))]


def test_intermittent_blocking_is_reported():
    """4분 끊고 1분 통과시키기를 반복하면 연속 5분은 없지만 최근 30분의 절반이 넘게 빈다 (#136)."""
    has_w = [True] * 60 + [False, False, False, False, True] * 12 + [True] * 40
    got = _watch(has_w)
    assert [ev for _, ev, _ in got] == ["start", "end"]          # 방해가 이어지는 동안 껐다 켜지 않는다
    assert got[0][0] == 60 + 17 and got[0][2] == 60               # 15번째로 빠진 분에 울리고, 시작은 처음 빠진 분
    assert got[1][0] == 120 + 3                                   # 마지막 묶음의 1분을 더해 5분 연속 들어온 분


def test_sparse_loss_is_not_reported():
    assert _watch([i % 10 >= 4 for i in range(300)]) == []        # 10분마다 4분(40%)은 기준 아래다
    assert _watch([i % 2 == 0 for i in range(300)])[0][:2] == (29, "start")   # 정확히 절반이면 울린다


def test_long_outage_ends_after_steady_recovery():
    got = _watch([True] * 40 + [False] * 60 + [True] * 20 + [False] + [True] * 40)
    assert [g[:2] for g in got] == [(44, "start"), (104, "end")]  # 5분 연속 들어온 분에 끝나고, 한 분 빠져도 다시 울리지 않는다


def test_watch_state_roundtrip_and_old_state():
    has_w = [True] * 5 + [False, False, False, False, True] * 8 + [True] * 10
    whole = _watch(has_w)
    for cut in range(len(has_w)):
        a, b = PowerWatch(), PowerWatch()
        first = _watch(has_w[:cut], a)
        b.load_state(json.loads(json.dumps(a.state_dict())))
        rest = [(i + cut, ev, b.event(ev)["onset_ts"] // MIN) for i, x in enumerate(has_w[cut:])
                if (ev := b.step((i + cut) * MIN, x))]
        assert first + rest == whole, cut
    old = PowerWatch()
    old.load_state({"limit": 5, "run": 7, "onset_ts": 0, "active": True})   # #136 이전에 저장한 상태
    assert old.step(7 * MIN, True) == "end"


def test_longer_limit_is_not_overtaken_by_window_rule():
    assert _watch([True] * 5 + [False] * 25, PowerWatch(20)) == [(24, "start", 5)]


@pytest.fixture(scope="module")
def feed(tmp_path_factory):
    d = tmp_path_factory.mktemp("power")
    kf = d / "k.env"
    kf.write_text("\n".join(keygen_lines(IDS)), encoding="utf-8")
    ks = KeyStore(kf)
    pub = CollectPublisher()
    run([VirtualFridge("lab01", "fr01", build_scenario(160, seed=5), ks, BootCounter(d))], pub, T0, speed=0, log=None)
    return ks, [(m.topic, m.payload) for m in pub.messages if m.topic.endswith(("pwr/tele", "env/tele"))]


def _minute(payload):
    return (json.loads(json.loads(payload)["body"])["ts"] - T0) // MIN


def _service(ks, art, out, boot=1, **kw):
    keys = {i: ks.get(i) for i in IDS[:2]}
    return DetectorService(art, "lab01", "fr01", keys, Signer(IDS[3], ks.get(IDS[3]), boot),
                           publish=lambda t, p, r: out.append((t, p)), clock="message", log=None, **kw)


def _alarms(out):
    return [json.loads(json.loads(p)["body"])["v"] for t, p in out if t.endswith("/det/alarm")]


def _drop_pwr(tele, lo, hi):
    return [(t, p) for t, p in tele if not ("/pwr/" in t and lo <= _minute(p) < hi)]


def test_power_lost_start_and_end(art, feed):
    ks, tele = feed
    out = []
    svc = _service(ks, art, out)
    for t, p in _drop_pwr(tele, 100, 110):   # 전력 노드 10분 두절
        svc.on_message(t, p)
    svc.finish()
    ev = [a for a in _alarms(out) if a["module"] == "power_lost"]
    assert [a["event"] for a in ev] == ["start", "end"]
    assert ev[0]["onset_ts"] == ev[1]["onset_ts"] == T0 + 100 * MIN and ev[0]["sensors"] == "?"
    when = [json.loads(json.loads(p)["body"])["ts"] for t, p in out
            if t.endswith("/det/alarm") and json.loads(json.loads(p)["body"])["v"]["module"] == "power_lost"]
    assert when == [T0 + (100 + POWER_LOST_MIN) * MIN, T0 + 111 * MIN]   # 5번째 결측 분 끝, 돌아온 분 끝
    # 서명·순서가 규약대로다
    last = {}
    for t, p in out:
        code, body = verify(t, p, {IDS[3]: ks.get(IDS[3])}, last, clock="message")
        assert code == "ok"
        last[body["id"]] = (body["boot"], body["seq"])
    # det/est는 끊긴 동안에도 계속 나간다 (직전 전력값으로)
    est = [json.loads(json.loads(p)["body"])["v"]["bin_ts"] for t, p in out if t.endswith("/det/est")]
    assert all(T0 + m * MIN in est for m in range(100, 110))


def test_short_dropout_has_no_alarm(art, feed):
    ks, tele = feed
    out = []
    svc = _service(ks, art, out)
    for t, p in _drop_pwr(tele, 100, 100 + POWER_LOST_MIN - 1):
        svc.on_message(t, p)
    svc.finish()
    assert not [a for a in _alarms(out) if a["module"] == "power_lost"]


def test_power_never_arrives(art, feed):
    """탐지기를 켠 뒤 전력이 한 번도 안 오면 엔진은 돌지 않지만(det/est 없음) power_lost는 알린다."""
    ks, tele = feed
    out = []
    svc = _service(ks, art, out)
    for t, p in tele:
        if "/env/" in t and _minute(p) < 10:
            svc.on_message(t, p)
    svc.finish()
    assert not [t for t, _ in out if t.endswith("/det/est")]
    ev = _alarms(out)
    assert [(a["event"], a["module"], a["onset_ts"]) for a in ev] == [("start", "power_lost", T0)]


def test_power_lost_survives_restart(art, feed, tmp_path):
    ks, tele = feed
    paths = dict(last_path=tmp_path / "last.json", engine_path=tmp_path / "engine.json")
    msgs = _drop_pwr(tele, 100, 112)
    out1, out2 = [], []
    first = _service(ks, art, out1, **paths)
    for t, p in msgs:
        if _minute(p) >= 108:
            break
        first.on_message(t, p)
    first.finish()
    first._save_last()
    first.save_engine()
    assert [a["event"] for a in _alarms(out1) if a["module"] == "power_lost"] == ["start"]
    second = _service(ks, art, out2, boot=2, **paths)
    for t, p in msgs:
        if _minute(p) >= 108:
            second.on_message(t, p)
    second.finish()
    assert second.resumed and second.power.active is False
    assert [a["event"] for a in _alarms(out2) if a["module"] == "power_lost"] == ["end"]   # 시작을 다시 보내지 않는다


def test_restart_gap_is_not_power_loss(art, feed, tmp_path):
    """탐지기가 꺼져 있던 공백(빈 구간으로 메움)은 전력 두절이 아니다."""
    ks, tele = feed
    paths = dict(last_path=tmp_path / "last.json", engine_path=tmp_path / "engine.json")
    first = _service(ks, art, [], **paths)
    for t, p in tele:
        if _minute(p) >= 60:
            break
        first.on_message(t, p)
    first.finish()
    first._save_last()
    first.save_engine()
    out = []
    second = _service(ks, art, out, boot=2, **paths)
    for t, p in tele:
        if _minute(p) >= 60 + POWER_LOST_MIN + 3:
            second.on_message(t, p)
    second.finish()
    assert second.resumed and second.filler == POWER_LOST_MIN + 3
    assert not [a for a in _alarms(out) if a["module"] == "power_lost"]


def test_evaluate_counts_power_lost_separately():
    n = 120
    gt = pd.DataFrame({"ts": [T0 + m * MIN for m in range(n)], "T_true": 4.0, "attack": None})
    est = pd.DataFrame({"bin_ts": gt["ts"], "T_rep": 4.0, "T_est": 4.0, "alarm": False})
    al = pd.DataFrame([{"ts": T0 + 50 * MIN, "event": "start", "module": "power_lost", "sensors": "?", "onset_ts": T0},
                       {"ts": T0 + 60 * MIN, "event": "end", "module": "power_lost", "sensors": "?", "onset_ts": T0}])
    s = evaluate(gt, est, al)["summary"]
    assert s["false_alarms"] == 0 and s["power_lost_alarms"] == 1
