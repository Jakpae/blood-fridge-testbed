"""평가 지표: 에뮬레이터 → 탐지 서비스(MQTT 없이) 결과로 계산한다."""
import pandas as pd

from detection.evaluate import attack_segments, evaluate, from_messages
from detection.influx import minute_table
from detection.service import DetectorService, Signer
from emulator.keys import KeyStore, keygen_lines
from emulator.publishers import CollectPublisher
from emulator.runner import VirtualFridge, run
from emulator.scenario import AttackSpec, build_scenario
from emulator.state import BootCounter

T0 = 1_797_724_800_000
IDS = [f"lab01/fr01/{n}" for n in ("pwr", "env", "gt", "det")]


def test_attack_segments():
    gt = pd.DataFrame({"ts": [i * 60_000 for i in range(10)],
                       "attack": [None, None, "offset", "offset", None, "missing", "missing", None, None, "drift"]})
    assert attack_segments(gt) == [{"kind": "offset", "start_min": 2, "end_min": 4},
                                   {"kind": "missing", "start_min": 5, "end_min": 7},
                                   {"kind": "drift", "start_min": 9, "end_min": 10}]


def test_evaluate_end_to_end(art, tmp_path):
    kf = tmp_path / "k.env"
    kf.write_text("\n".join(keygen_lines(IDS)), encoding="utf-8")
    ks = KeyStore(kf)
    df = build_scenario(330, seed=2026, attack=AttackSpec("offset", 250))
    pub = CollectPublisher()
    run([VirtualFridge("lab01", "fr01", df, ks, BootCounter(tmp_path))], pub, T0, speed=0, log=None)
    out = []
    svc = DetectorService(art, "lab01", "fr01", {i: ks.get(i) for i in IDS[:2]},
                          Signer(IDS[3], ks.get(IDS[3]), 1), lambda t, p, r: out.append((t, p)),
                          clock="message", log=None)
    for m in pub.messages:
        if m.topic.endswith(("pwr/tele", "env/tele")):
            svc.on_message(m.topic, m.payload)
    gt, est, al = from_messages([(m.topic, m.payload) for m in pub.messages if m.topic.endswith("gt/tele")] + out)
    r = evaluate(gt, est, al)
    s = r["summary"]
    assert s["attacks"] == 1 and s["detected"] == 1
    assert s["false_alarms"] == 0
    ep = r["episodes"][0]
    assert ep["attack"] == "offset" and 0 <= ep["delay_min"] <= 10
    assert ep["MAE_restored"] < ep["MAE_reported"]


def test_minute_table_from_influx_rows():
    pwr = pd.DataFrame({"ts": [0, 10_000, 60_000], "v_W": [30, 40, 300], "v_Ta": [22, 22, 23]})
    env = pd.DataFrame({"ts": [0, 10_000, 180_000], "v_T": [4.0, 4.2, 5.0], "v_Te": [-8, -8, -9]})
    m = minute_table(pwr, env)
    assert list(m.ts) == [0, 60_000, 120_000, 180_000]          # 빠진 분(2분째)도 행이 있다
    assert m.W[0] == 35 and m["T"][0] == 4.1 and pd.isna(m.W[2]) and m["T"][3] == 5.0
