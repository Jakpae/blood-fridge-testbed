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


def test_influx_time_parsing_to_ms(monkeypatch):
    """InfluxDB의 RFC3339 시각이 epoch ms로 바뀌어야 한다 (pandas 해상도와 무관)."""
    from detection.influx import Influx
    csv = (",result,table,_time,v_T\r\n"
           ",_result,0,2026-12-21T00:00:10.000Z,4.1\r\n"
           ",_result,0,2026-12-21T00:01:00.500Z,4.2\r\n")

    class R:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return csv.encode()

    monkeypatch.setattr("detection.influx.urlopen", lambda *a, **k: R())
    df = Influx(token="x").fields("tele", "tele", "lab01/fr01/env", "0", "now()")
    assert list(df.ts) == [1_797_811_210_000, 1_797_811_260_500]
    assert list(df.v_T) == [4.1, 4.2]


def test_aftermath_alarm_counted_separately():
    gt = pd.DataFrame({"ts": [m * 60_000 for m in range(300)],
                       "T_true": 4.0, "attack": [("offset" if 100 <= m < 150 else None) for m in range(300)]})
    est = pd.DataFrame({"bin_ts": gt.ts, "T_rep": 4.0, "T_est": 4.0, "alarm": False})
    al = pd.DataFrame({"ts": [(m + 1) * 60_000 for m in (105, 160, 250)], "event": "start",
                       "onset_ts": 0, "sensors": "T"})
    s = evaluate(gt, est, al)["summary"]
    assert s["detected"] == 1 and s["aftermath_alarms"] == 1 and s["false_alarms"] == 1


class _FakeInflux:
    """bucket별 표를 돌려주는 가짜 InfluxDB. 없는 bucket은 404."""

    def __init__(self, tables):
        self.tables = tables
        self.calls = []

    def fields(self, bucket, measurement, node_id, start, stop):
        from urllib.error import HTTPError

        self.calls.append((bucket, measurement))
        if bucket not in self.tables:
            raise HTTPError("http://x", 404, "bucket not found", {}, None)
        return self.tables[bucket].get(measurement, pd.DataFrame()).copy()


def _gt_row():
    return pd.DataFrame({"ts": [0], "v_T_true": [4.0], "v_attack": [None]})


def test_from_influx_gt_bucket_and_fallback():
    from detection.evaluate import from_influx

    # 분리 후: gt bucket에서 읽음
    ix = _FakeInflux({"gt": {"tele": _gt_row()}, "tele": {}})
    gt, _, _ = from_influx(ix, "lab01", "fr01", "0", "1")
    assert ix.calls[0] == ("gt", "tele") and len(gt) == 1
    # 분리 전: gt bucket이 없으면 tele bucket
    ix = _FakeInflux({"tele": {"tele": _gt_row()}})
    gt, _, _ = from_influx(ix, "lab01", "fr01", "0", "1")
    assert ("tele", "tele") in ix.calls and len(gt) == 1
    # gt bucket은 있지만 비어 있으면 tele bucket
    ix = _FakeInflux({"gt": {}, "tele": {"tele": _gt_row()}})
    gt, _, _ = from_influx(ix, "lab01", "fr01", "0", "1")
    assert len(gt) == 1


def test_margin_to_6c():
    # 100분부터 히터 공격, 실제 온도는 120분에 6°C를 넘는다
    T = [4.0 if m < 100 else 4.0 + 0.1 * (m - 100) for m in range(200)]
    gt = pd.DataFrame({"ts": [m * 60_000 for m in range(200)], "T_true": T,
                       "attack": [("defrost_replay" if 100 <= m < 160 else None) for m in range(200)]})
    est = pd.DataFrame({"bin_ts": gt.ts, "T_rep": 4.0, "T_est": T, "alarm": False})

    def run(alarm_min):
        al = pd.DataFrame({"ts": [(alarm_min + 1) * 60_000], "event": "start", "onset_ts": 0, "sensors": "T+P"})
        return evaluate(gt, est, al)

    early = run(112)            # 넘기 9분 전 경보
    ep = early["episodes"][0]
    assert ep["cross_6c_min"] == 21 and ep["margin_6c_min"] == 9
    assert early["summary"]["exceeded_6c"] == 1 and early["summary"]["alarm_before_6c"] == 1
    late = run(130)             # 넘은 뒤 경보
    assert late["episodes"][0]["margin_6c_min"] == -9
    assert late["summary"]["alarm_before_6c"] == 0
