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
