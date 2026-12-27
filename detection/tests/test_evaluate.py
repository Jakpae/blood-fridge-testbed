"""평가 지표: 에뮬레이터 → 탐지 서비스(MQTT 없이) 결과로 계산한다."""
import pandas as pd
import pytest

from detection.evaluate import alarm_bins, attack_segments, evaluate, from_influx, from_messages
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
    gt, _, _ = from_influx(ix, "lab01", "fr01", "-1h", "now()")
    assert ix.calls[0] == ("gt", "tele") and len(gt) == 1
    # 분리 전: gt bucket이 없으면 tele bucket
    ix = _FakeInflux({"tele": {"tele": _gt_row()}})
    gt, _, _ = from_influx(ix, "lab01", "fr01", "-1h", "now()")
    assert ("tele", "tele") in ix.calls and len(gt) == 1
    # gt bucket은 있지만 비어 있으면 tele bucket
    ix = _FakeInflux({"gt": {}, "tele": {"tele": _gt_row()}})
    gt, _, _ = from_influx(ix, "lab01", "fr01", "-1h", "now()")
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

    early = run(112)            # 113분에 나간 경보: 넘기 8분 전
    ep = early["episodes"][0]
    assert ep["cross_6c_min"] == 21 and ep["margin_6c_min"] == 8
    assert early["summary"]["exceeded_6c"] == 1 and early["summary"]["alarm_before_6c"] == 1
    late = run(130)             # 넘은 뒤 경보
    assert late["episodes"][0]["margin_6c_min"] == -10
    assert late["summary"]["alarm_before_6c"] == 0
    # 원인이 된 분은 넘기 1분 전이지만 경보는 넘은 분에 나갔다: 넘기 전으로 세지 않는다 (#208)
    edge = run(120)
    assert edge["episodes"][0]["margin_6c_min"] == 0 and edge["summary"]["alarm_before_6c"] == 0
    assert run(119)["summary"]["alarm_before_6c"] == 1


def test_alert_delay_runs_until_the_alarm_is_sent():
    """30분에 시작한 공격을 31분 20초에 알리면 80초다. 31분에 6°C를 넘었으므로 넘기 전의 경보가 아니다 (#208)."""
    M = 60_000
    gt = pd.DataFrame({"ts": [i * M for i in range(121)], "T_true": [7.0 if i == 31 else 4.0 for i in range(121)],
                       "attack": ["offset" if i in (30, 31) else None for i in range(121)]})
    est = pd.DataFrame({"bin_ts": gt.ts, "T_rep": 4.0, "T_est": 4.0, "alarm": [i == 30 for i in range(121)]})
    r = evaluate(gt, est, pd.DataFrame({"ts": [31 * M + 20_000], "event": ["start"]}))
    ep = r["episodes"][0]
    assert ep["delay_min"] == 0 and ep["alert_delay_min"] == pytest.approx(80 / 60, abs=1e-3)
    assert ep["margin_6c_min"] == pytest.approx(-20 / 60, abs=1e-3) and r["summary"]["alarm_before_6c"] == 0


def test_false_alarm_rate_excludes_aftermath():
    """공격 1분, 종료 여파 60분, 나머지 60분. 여파와 나머지에 경보가 하나씩이면 24건/일이다 (#208)."""
    M = 60_000
    gt = pd.DataFrame({"ts": [i * M for i in range(121)], "T_true": 4.0,
                       "attack": ["offset" if i == 30 else None for i in range(121)]})
    est = pd.DataFrame({"bin_ts": gt.ts, "T_rep": 4.0, "T_est": 4.0, "alarm": [i in (40, 110) for i in range(121)]})
    al = pd.DataFrame({"ts": [41 * M, 111 * M], "event": "start"})
    s = evaluate(gt, est, al)["summary"]
    assert s["aftermath_alarms"] == 1 and s["false_alarms"] == 1 and s["false_alarms_per_day"] == pytest.approx(24)
    part = evaluate(gt, est.iloc[91:], pd.DataFrame({"ts": [6 * M, 111 * M], "event": "start"}))["summary"]
    assert part["false_alarms"] == 2 and part["false_alarms_per_day"] == pytest.approx(48)   # 추정 범위(91~120분) 안의 1건 / 30분
    assert evaluate(gt.iloc[30:80], est.iloc[30:80], al.iloc[:1])["summary"]["false_alarms_per_day"] is None


@pytest.mark.parametrize("attack", [None, "drift"])
def test_recording_without_estimates(attack):
    """전력이 처음부터 없어 det/est가 없는 기록: 두절 경보를 세고, 공격은 미탐, 오경보율은 알 수 없음이다 (#208)."""
    from detection.service import alarm_values
    key = bytes(32)
    sg, sd = Signer("lab01/fr01/gt", key, 1), Signer("lab01/fr01/det", key, 1)
    msgs = [("bft/v1/lab01/fr01/gt/tele", sg.seal(T0 + i * 60_000, {"T_true": 4.0, "attack": attack if i > 2 else None}))
            for i in range(8)]
    msgs.append(("bft/v1/lab01/fr01/det/alarm", sd.seal(T0 + 7 * 60_000, alarm_values(
        {"event": "start", "module": "power_lost", "sensors": "?", "onset_ts": T0}))))
    r = evaluate(*from_messages(msgs))
    s = r["summary"]
    assert s["power_lost_alarms"] == 1 and s["minutes_evaluated"] == 0 and s["false_alarms_per_day"] is None
    assert s["attacks"] == (attack is not None) and s["detected"] == 0
    if attack is None:
        s = evaluate(*from_messages(msgs), control_window=(T0, T0 + 8 * 60_000))["summary"]
        assert s["control_alarms"] is None and s["control_detected"] is None
    assert all(ep["MAE_restored_all"] is None and ep["alarm_before"] is None for ep in r["episodes"])


def test_minute_table_pressure_matches_live_binner():
    """P와 Te가 섞인 분, Te만 있는 분, :50→:00 경계에서 실시간 binning과 같은 압력 (#25 리뷰)."""
    from detection.binning import MinuteBinner

    rows = []
    for k in range(18):                     # 3분 × 6틱
        ts = k * 10_000
        v = {"T": 4.0 + 0.01 * k, "Te": -8.0 - 0.1 * k}
        if k < 6 or k % 2 == 0:             # 0분: 모두 P 있음 / 1분: 섞임 / 2분: 짝수만 P
            v["P"] = 210.0 + k
        if 12 <= k:
            v.pop("P", None)                # 2분: Te만
        rows.append((ts, v))
    b = MinuteBinner()
    for ts, v in rows:
        b.add("env", ts, v)
        b.add("pwr", ts, {"W": 300.0, "Ta": 22.0})
    live = {bin_ts: vals["P"] for bin_ts, vals in b.flush()}

    env = pd.DataFrame([{"ts": ts, "v_T": v["T"], "v_Te": v["Te"], "v_P": v.get("P")} for ts, v in rows])
    pwr = pd.DataFrame({"ts": [ts for ts, _ in rows], "v_W": 300.0, "v_Ta": 22.0})
    table = minute_table(pwr, env).set_index("ts")["P"].to_dict()
    assert set(live) == set(table) == {0, 60_000, 120_000}
    for k in live:
        assert abs(live[k] - table[k]) < 1e-12, k


class _RangeInflux:
    """[start, stop) 시간 범위를 실제 InfluxDB처럼 적용하는 가짜."""

    def __init__(self, tables):
        self.tables = tables

    def fields(self, bucket, measurement, node_id, start, stop):
        from detection.evaluate import flux_time_ms

        df = self.tables.get((bucket, measurement), pd.DataFrame())
        if df.empty:
            return df.copy()
        a, b = flux_time_ms(start), flux_time_ms(stop)
        return df[(df["ts"] >= a) & (df["ts"] < b)].reset_index(drop=True)


def test_from_influx_aligns_det_window_with_gt():
    """gt는 구간 시작, det는 구간 끝 시각이다. [1분, 3분) 조회에서 2분 구간의 경보(3분에 발행)를 빠뜨리면 안 된다 (#25 리뷰)."""
    from detection.evaluate import from_influx

    M = 60_000
    gt = pd.DataFrame({"ts": [k * 10_000 for k in range(24)], "v_T_true": 4.0,
                       "v_attack": [("offset" if k >= 12 else None) for k in range(24)]})
    est = pd.DataFrame({"ts": [(m + 1) * M for m in range(4)], "v_bin_ts": [m * M for m in range(4)],
                        "v_T_rep": 2.5, "v_T_est": 4.0, "v_alarm": [False, False, True, True]})
    al = pd.DataFrame({"ts": [1 * M, 3 * M], "v_event": ["start", "start"], "v_onset_ts": [0, 2 * M],
                       "v_sensors": ["T", "T"]})
    ix = _RangeInflux({("gt", "tele"): gt, ("tele", "est"): est, ("tele", "alarm"): al})
    g, e, a = from_influx(ix, "lab01", "fr01", "1970-01-01T00:01:00Z", "1970-01-01T00:03:00Z")
    assert sorted(e["bin_ts"]) == [M, 2 * M]                 # 구간 시작이 [1분, 3분) 안
    assert list(a["ts"]) == [3 * M]                          # 0분 구간 경보(1분 발행)는 빠지고 2분 구간 경보는 포함
    r = evaluate(g, e, a)
    assert r["summary"]["detected"] == 1 and r["episodes"][0]["delay_min"] == 0


def test_flux_time_parsing():
    from detection.evaluate import flux_time_ms

    now = 1_797_811_200_000
    assert flux_time_ms("now()", now) == now
    assert flux_time_ms("-7d", now) == now - 7 * 86_400_000
    assert flux_time_ms("-1h30m", now) == now - 90 * 60_000
    assert flux_time_ms("2026-12-21T00:00:00Z") == 1_797_811_200_000


def test_from_messages_counts_redelivery_once():
    import json as _j

    from detection.evaluate import from_messages

    def msg(topic, seq, v):
        body = _j.dumps({"id": "lab01/fr01/det", "boot": 1, "seq": seq, "ts": 60_000, "v": v})
        return topic, _j.dumps({"body": body, "tag": "0" * 64}).encode()

    m = msg("bft/v1/lab01/fr01/det/est", 1, {"bin_ts": 0, "T_est": 4.0, "alarm": False})
    g, e, a = from_messages([m, m])          # QoS 1 재전달
    assert len(e) == 1


def _offset_first_minute_influx():
    """첫 분(0분)만 offset 공격이고, 그 분의 start 경보가 60,000 ms(구간 끝)에 발행된 자료 (#25 재리뷰)."""
    M = 60_000
    gt = pd.DataFrame({"ts": [k * 10_000 for k in range(30)], "v_T_true": 4.0,
                       "v_attack": [("offset" if k < 6 else None) for k in range(30)]})
    est = pd.DataFrame({"ts": [(m + 1) * M for m in range(5)], "v_bin_ts": [m * M for m in range(5)],
                        "v_T_rep": 2.5, "v_T_est": 4.0, "v_alarm": [True, False, False, False, False]})
    al = pd.DataFrame({"ts": [1 * M], "v_event": ["start"], "v_onset_ts": [0], "v_sensors": ["T"]})
    return _RangeInflux({("gt", "tele"): gt, ("tele", "est"): est, ("tele", "alarm"): al})


@pytest.mark.parametrize("now", [180_000, 210_000])
def test_from_influx_relative_window_mid_minute(now):
    """-3m ~ now() 조회를 분 경계(180초)에서 하든 분 중간(210초)에서 하든 같은 분을 고르고, 탐지를 놓치지 않는다."""
    from detection.evaluate import from_influx

    g, e, a = from_influx(_offset_first_minute_influx(), "lab01", "fr01", "-3m", "now()", now_ms=now)
    assert sorted(e["bin_ts"]) == [0, 60_000, 120_000]
    assert sorted(set(g["ts"] // 60_000 * 60_000)) == [0, 60_000, 120_000]
    assert len(g) == 18                                      # 3분 x 6표본, 분마다 정답 전체
    assert list(a["ts"]) == [60_000]
    r = evaluate(g, e, a)
    assert r["summary"]["detected"] == 1


def _case(attack=(10, 20), alarm=(), starts=(), n=30, rep_nan=(), est_nan=()):
    """분 단위 합성 자료 (#137). 실제 온도 5, 보고값 3(오차 2), 복원값 4.5(오차 0.5)."""
    M = 60_000
    gt = pd.DataFrame({"ts": [m * M for m in range(n)], "T_true": 5.0,
                       "attack": ["offset" if attack and attack[0] <= m < attack[1] else None for m in range(n)]})
    est = pd.DataFrame({"bin_ts": [m * M for m in range(n)],
                        "T_rep": [float("nan") if m in rep_nan else 3.0 for m in range(n)],
                        "T_est": [float("nan") if m in est_nan else 4.5 for m in range(n)],
                        "alarm": [m in alarm for m in range(n)]})
    al = pd.DataFrame([{"ts": (m + 1) * M, "event": "start", "onset_ts": m * M, "sensors": "T", "module": mod}
                       for m, mod in starts], columns=["ts", "event", "onset_ts", "sensors", "module"])
    return gt, est, al


def test_missed_attack_keeps_whole_interval_error():
    """미탐 회차는 기존 MAE가 비지만, 전체 구간 오차와 관측 지연(공격 길이)은 남는다."""
    ep = evaluate(*_case())["episodes"][0]
    assert ep["detected"] is False and ep["delay_min"] is None and ep["MAE_restored"] is None
    assert ep["MAE_reported_all"] == 2.0 and ep["MAE_restored_all"] == 0.5
    assert ep["delay_obs_min"] == 10 and ep["alarm_before"] is False


def test_whole_interval_error_counts_valid_minutes():
    ep = evaluate(*_case(alarm=range(14, 20), starts=[(14, "level")], rep_nan=(12, 15), est_nan=(11,)))["episodes"][0]
    assert ep["detected"] is True and ep["delay_min"] == ep["delay_obs_min"] == 4
    assert (ep["reported_min"], ep["restored_min"]) == (8, 9)
    assert ep["MAE_reported"] == 2.0 and ep["MAE_reported_all"] == 2.0


def test_all_missing_values_give_none():
    ep = evaluate(*_case(alarm=range(10, 20), starts=[(10, "level")], rep_nan=range(10, 20)))["episodes"][0]
    assert ep["MAE_reported"] is None and ep["MAE_reported_all"] is None and ep["reported_min"] == 0
    assert ep["MAE_restored_all"] == 0.5


def test_alarm_already_on_before_attack():
    """공격 전에 켜진 경보가 이어지면 미탐으로 세되 `alarm_before`로 구별한다."""
    r = evaluate(*_case(alarm=range(5, 20), starts=[(5, "level")]))
    ep = r["episodes"][0]
    assert ep["detected"] is False and ep["alarm_before"] is True
    assert r["summary"]["false_alarms"] == 1
    assert evaluate(*_case(attack=(0, 5)))["episodes"][0]["alarm_before"] is None     # 앞선 분이 없음


def test_control_window_counts_alarms_without_attack():
    M = 60_000
    gt, est, al = _case(attack=None, starts=[(9, "level"), (10, "level"), (19, "switch"), (20, "level"), (12, "power_lost")])
    s = evaluate(gt, est, al, control_window=(10 * M, 20 * M))["summary"]
    assert s["control_alarms"] == 2 and s["control_detected"] is True      # 끝 분과 power_lost는 빼고 센다
    assert s["false_alarms"] == 4
    assert evaluate(gt, est, al)["summary"]["control_alarms"] is None
    empty = evaluate(gt, est, al.iloc[:0], control_window=(10 * M, 20 * M))["summary"]
    assert empty["control_alarms"] == 0 and empty["control_detected"] is False
    with pytest.raises(ValueError):
        evaluate(*_case(), control_window=(10 * M, 20 * M))


@pytest.mark.parametrize("wait_s", [0, 15, 59, 60, 90])
def test_waited_alarm_counted_in_its_own_minute(wait_s):
    """늦은 표본을 60초 넘게 기다린 경보도 원인이 된 분으로 센다 (#170)."""
    late = lambda m: pd.DataFrame({"ts": [(m + 1) * 60_000 + wait_s * 1000], "event": "start", "module": "level",
                                   "onset_ts": m * 60_000, "sensors": "T"})
    gt, est, _ = _case(alarm=range(9, 12))
    r = evaluate(gt, est, late(9))                       # 공격(10분~) 직전 분의 오경보
    assert r["summary"]["detected"] == 0 and r["summary"]["false_alarms"] == 1
    gt, est, _ = _case(alarm=range(14, 20))
    ep = evaluate(gt, est, late(14))["episodes"][0]
    assert ep["delay_min"] == 4 and ep["alert_delay_min"] == pytest.approx(5 + wait_s / 60, abs=1e-3)


def test_alarm_bins_pairs_starts_in_order():
    """한꺼번에 닫힌 구간들의 경보, 이벤트 없이 켜진 구간, est가 없는 경우."""
    est = pd.DataFrame({"bin_ts": [m * 60_000 for m in range(30)], "alarm": [m in (3, 10, 12, 13) for m in range(30)]})
    now = 14 * 60_000 + 5_000
    al = pd.DataFrame({"ts": [now, now + 1, now + 2, now + 3], "event": ["start", "end", "start", "start"],
                       "module": ["thermal", "thermal", "thermal", "env_lost"]})
    assert alarm_bins(est, al) == [10, 13, 12, 13]        # 3분은 경보 이벤트가 없어 건너뛴다. env_lost와 end는 ts 기준
    assert alarm_bins(est.iloc[:0], al) == [13, 13, 13, 13]


@pytest.mark.parametrize("lost", [None, 0, 1, 2])
def test_lost_start_does_not_shift_other_alarms(lost):
    """start 하나가 빠져도 나머지 경보는 제 분에 남는다 (#203). 둘째 경보는 표본을 90초 기다렸다."""
    on = [10, 13, 17]
    est = pd.DataFrame({"bin_ts": [m * 60_000 for m in range(30)], "alarm": [m in on for m in range(30)]})
    al = pd.DataFrame({"ts": [(m + 1) * 60_000 + w for m, w in zip(on, (2_000, 90_000, 2_000))], "event": "start",
                       "module": "thermal"})
    keep = [i for i in range(3) if i != lost]
    assert alarm_bins(est, al.iloc[keep].reset_index(drop=True)) == [on[i] for i in keep]


def test_lost_est_does_not_shift_other_alarms():
    """꺼진 분의 est가 빠져 켜진 분이 하나로 보여도, 다음 경보가 앞 경보의 분을 가져가지 않는다 (#203)."""
    est = pd.DataFrame({"bin_ts": [m * 60_000 for m in range(30) if m != 11], "alarm": [m in (10, 12) for m in range(30) if m != 11]})
    al = pd.DataFrame({"ts": [11 * 60_000 + 2_000, 13 * 60_000 + 2_000], "event": "start", "module": "thermal"})
    assert alarm_bins(est, al) == [10, 12]


def test_detection_is_not_lost_with_an_earlier_start():
    """공격 직전 오경보의 start가 빠져도, 공격 첫 분의 탐지가 미탐과 오경보로 바뀌지 않는다 (#203)."""
    minutes = range(400)
    gt = pd.DataFrame({"ts": [m * 60_000 for m in minutes], "T_true": 4.0,
                       "attack": ["drift" if 240 <= m < 300 else None for m in minutes]})
    est = pd.DataFrame({"bin_ts": gt.ts, "T_rep": 4.0, "T_est": 4.0,
                        "alarm": [m in (236, 237) or 240 <= m < 300 for m in minutes]})
    al = pd.DataFrame({"ts": [241 * 60_000 + 30_000], "event": "start", "module": "virtual", "onset_ts": 0, "sensors": "T"})
    r = evaluate(gt, est, al)
    assert r["episodes"][0]["delay_min"] == 0 and r["summary"]["false_alarms"] == 0


def test_alarm_kept_while_estimates_are_missing():
    """수집기가 끊긴 동안의 경보만 late로 남고 est가 없어도 제 분의 탐지로 센다 (규약 v1.7, #223)."""
    minutes = range(400)
    gt = pd.DataFrame({"ts": [m * 60_000 for m in minutes], "T_true": 4.0,
                       "attack": ["offset" if 240 <= m < 300 else None for m in minutes]})
    est = pd.DataFrame({"bin_ts": gt.ts, "T_rep": 2.5, "T_est": 4.0, "alarm": [245 <= m < 300 for m in minutes]})
    est = est[(est.bin_ts < 235 * 60_000) | (est.bin_ts >= 260 * 60_000)]        # 235~259분에 끊김
    al = pd.DataFrame({"ts": [246 * 60_000 + 2_000], "event": "start", "module": "thermal", "onset_ts": 0, "sensors": "T"})
    r = evaluate(gt, est, al)
    ep = r["episodes"][0]
    assert ep["delay_min"] == 5 and ep["alert_delay_min"] == pytest.approx(6 + 2 / 60, abs=1e-3)   # 260분으로 밀리지 않는다
    assert r["summary"]["false_alarms"] == 0
    assert not evaluate(gt, est, al.iloc[:0])["episodes"][0]["detected"]          # v1.7 전에는 미탐이 됐다


def test_influx_keeps_waited_alarm_at_range_edges():
    """조회 범위 끝 분의 늦은 경보는 남기고, 시작 직전 분의 늦은 경보는 뺀다 (#170)."""
    m = 60_000
    gt = pd.DataFrame({"ts": range(10 * m, 14 * m, 10_000), "v_T_true": 4.0, "v_attack": "offset"})
    est = pd.DataFrame({"ts": [11 * m + 90_000, 12 * m, 13 * m, 14 * m + 90_000, 15 * m + 60_000],
                        "v_bin_ts": [9 * m, 10 * m, 11 * m, 13 * m, 14 * m], "v_T_rep": 2.5, "v_T_est": 4.0,
                        "v_alarm": [True, False, False, True, True]})
    al = pd.DataFrame({"ts": [11 * m + 90_000, 14 * m + 90_000], "v_event": "start", "v_onset_ts": 0,
                       "v_sensors": "T", "v_module": "thermal"})
    ix = _RangeInflux({("gt", "tele"): gt, ("tele", "est"): est, ("tele", "alarm"): al})
    r = evaluate(*from_influx(ix, "lab01", "fr01", "1970-01-01T00:10:00Z", "1970-01-01T00:14:00Z"))
    assert r["summary"]["false_alarms"] == 0 and r["episodes"][0]["delay_min"] == 3
