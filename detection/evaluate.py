"""탐지 성능 평가: 정답(gt/tele)과 탐지 결과(det/est, det/alarm)를 비교한다.

네트워크 실험(#8)에서 조건(패킷 손실, 지연, 보안 설정 등)마다 같은 지표를 계산하기 위한 도구다.
지표 정의는 simulation/step3_evaluate.py와 맞췄다.

- 공격 구간: gt의 `attack`이 null이 아닌 연속 구간 (분 단위)
- 탐지 지연: 공격 시작 ~ 그 이후 첫 경보 시작(det/alarm event=start)까지 [분]. 공격 구간 안에 경보가 없으면 미탐
- 오경보: 공격 구간 밖에서 시작된 경보 (하루당 횟수). 공격 종료 후 60분 안의 경보는 `aftermath_alarms`로 따로 센다
- 복원 오차: 공격 구간에서 경보가 켜진 분의 |T_est - T_true| 평균 (보고값 오차 |T_rep - T_true|와 비교)
- 결측 복원: gt.attack == "missing" 구간에서 T_rep이 없는 분의 |T_est - T_true|
- 6°C 여유: 실제 온도가 처음 6°C를 넘은 분 - 첫 경보 분 (`margin_6c_min`, 음수면 넘은 뒤 경보)
"""
from __future__ import annotations

from urllib.error import HTTPError

import numpy as np
import pandas as pd

MIN = 60_000
AFTERMATH_MIN = 60   # 공격 종료 후 이 시간 안에 시작된 경보는 오경보와 따로 센다
SAFE_LIMIT = 6.0     # 적혈구 보관 상한 [°C] (simulation/config.py와 같음)


def _minute(ts):
    return (np.asarray(ts, dtype="int64") // MIN).astype("int64")


def attack_segments(gt: pd.DataFrame) -> list[dict]:
    """gt(열: ts, attack) → [{kind, start_min, end_min}] (end는 포함하지 않음)."""
    if gt.empty:
        return []
    per: dict[int, str | None] = {}
    for m, a in zip(_minute(gt["ts"]), gt["attack"]):
        a = a if isinstance(a, str) and a else None     # NaN, None, "" → 공격 없음
        if per.get(int(m)) is None:
            per[int(m)] = a
    segs, cur = [], None
    for m, a in sorted(per.items()):
        if a is not None and (cur is None or cur["kind"] != a or m != cur["end_min"]):
            if cur:
                segs.append(cur)
            cur = {"kind": a, "start_min": int(m), "end_min": int(m) + 1}
        elif a is not None:
            cur["end_min"] = int(m) + 1
        elif cur:
            segs.append(cur)
            cur = None
    if cur:
        segs.append(cur)
    return segs


def evaluate(gt: pd.DataFrame, est: pd.DataFrame, alarms: pd.DataFrame) -> dict:
    """gt: ts, T_true, attack / est: bin_ts, T_rep, T_est, alarm / alarms: ts(또는 bin), event, onset_ts, sensors.
    est의 bin_ts는 1분 구간 시작 시각(ms). alarms의 시각은 발행 시각(구간 끝)이라 1분을 빼서 구간에 맞춘다."""
    segs = attack_segments(gt)
    g = gt.assign(minute=_minute(gt["ts"])).groupby("minute")["T_true"].mean()
    e = est.assign(minute=_minute(est["bin_ts"])).set_index("minute").sort_index()
    starts = alarms[alarms["event"] == "start"].copy() if not alarms.empty else alarms
    if not starts.empty:
        starts["minute"] = _minute(starts["ts"]) - 1
    first_min = int(e.index.min()) if len(e) else int(g.index.min())
    last_min = int(e.index.max()) if len(e) else int(g.index.max())

    rows = []
    for s in segs:
        if s["kind"] == "missing":
            continue
        hit = starts[(starts["minute"] >= s["start_min"]) & (starts["minute"] < s["end_min"])] if not starts.empty else starts
        delay = int(hit["minute"].iloc[0] - s["start_min"]) if len(hit) else None
        mins = [m for m in range(s["start_min"], s["end_min"]) if m in e.index and m in g.index]
        al = [m for m in mins if bool(e.at[m, "alarm"])]
        # 6°C 여유: 실제 온도가 SAFE_LIMIT를 처음 넘은 분 - 첫 경보 분 (음수면 넘은 뒤에 경보)
        over = [m for m in range(s["start_min"], s["end_min"]) if m in g.index and g[m] > SAFE_LIMIT]
        cross = over[0] if over else None
        margin = (cross - (s["start_min"] + delay)) if (cross is not None and delay is not None) else None
        rows.append({
            "attack": s["kind"], "start_min": s["start_min"], "length_min": s["end_min"] - s["start_min"],
            "detected": delay is not None, "delay_min": delay,
            "sensors": hit["sensors"].iloc[0] if len(hit) and "sensors" in hit else None,
            "onset_err_min": (int(_minute([hit["onset_ts"].iloc[0]])[0]) - s["start_min"]) if len(hit) and "onset_ts" in hit else None,
            "MAE_reported": float(np.nanmean([abs(e.at[m, "T_rep"] - g[m]) for m in al])) if al else None,
            "MAE_restored": float(np.nanmean([abs(e.at[m, "T_est"] - g[m]) for m in al])) if al else None,
            "cross_6c_min": (cross - s["start_min"]) if cross is not None else None,
            "margin_6c_min": margin,
        })

    # 오경보: 공격 구간(missing 제외) 밖에서 시작된 경보
    attack_mins = set()
    for s in segs:
        if s["kind"] != "missing":
            attack_mins.update(range(s["start_min"], s["end_min"]))
    # 공격이 끝난 직후(AFTERMATH_MIN 안)의 경보는 '공격 종료 여파'로 따로 센다.
    # 보고값이 조작값에서 실제값으로 갑자기 돌아오는 것도 이상이기 때문이다 (simulation 평가에는 공격 종료가 없었다).
    after = set()
    for s in segs:
        if s["kind"] != "missing":
            after.update(range(s["end_min"], s["end_min"] + AFTERMATH_MIN))
    after -= attack_mins
    if starts.empty:
        false_starts = aftermath = 0
    else:
        outside = ~starts["minute"].isin(attack_mins)
        aftermath = int((outside & starts["minute"].isin(after)).sum())
        false_starts = int((outside & ~starts["minute"].isin(after)).sum())
    normal_days = max(1e-9, (last_min - first_min + 1 - len(attack_mins & set(range(first_min, last_min + 1)))) / 1440)

    # 결측 복원
    miss = []
    for s in segs:
        if s["kind"] == "missing":
            for m in range(s["start_min"], s["end_min"]):
                if m in e.index and m in g.index and pd.isna(e.at[m, "T_rep"]) and pd.notna(e.at[m, "T_est"]):
                    miss.append(abs(e.at[m, "T_est"] - g[m]))
    return {
        "episodes": rows,
        "summary": {
            "attacks": len(rows),
            "detected": sum(r["detected"] for r in rows),
            "delay_median_min": float(np.median([r["delay_min"] for r in rows if r["detected"]])) if any(r["detected"] for r in rows) else None,
            "exceeded_6c": sum(r["cross_6c_min"] is not None for r in rows),
            "alarm_before_6c": sum(r["margin_6c_min"] is not None and r["margin_6c_min"] > 0 for r in rows),
            "false_alarms": false_starts,
            "aftermath_alarms": aftermath,
            "false_alarms_per_day": false_starts / normal_days,
            "minutes_evaluated": last_min - first_min + 1,
            "missing_MAE": float(np.mean(miss)) if miss else None,
        },
    }


def _gt_fields(influx, gt_bucket, bucket, node, start, stop) -> pd.DataFrame:
    """정답은 gt bucket에 있다 (#19). 그 bucket이 없거나 비면 이전 구성대로 tele bucket을 본다."""
    try:
        gt = influx.fields(gt_bucket, "tele", node, start, stop)
    except HTTPError as e:
        if e.code != 404 or gt_bucket == bucket:
            raise
        gt = pd.DataFrame()
    if gt.empty and gt_bucket != bucket:
        gt = influx.fields(bucket, "tele", node, start, stop)
    return gt


def from_influx(influx, site, fridge, start, stop, bucket="tele", gt_bucket="gt") -> tuple:
    """InfluxDB에서 gt, est, alarm을 읽어 evaluate()의 입력 형식으로 바꾼다."""
    gt = _gt_fields(influx, gt_bucket or bucket, bucket, f"{site}/{fridge}/gt", start, stop)
    est = influx.fields(bucket, "est", f"{site}/{fridge}/det", start, stop)
    al = influx.fields(bucket, "alarm", f"{site}/{fridge}/det", start, stop)
    gt = gt.rename(columns={"v_T_true": "T_true", "v_attack": "attack"})
    if "attack" not in gt:
        gt["attack"] = None
    est = est.rename(columns={"v_bin_ts": "bin_ts", "v_T_rep": "T_rep", "v_T_est": "T_est", "v_alarm": "alarm"})
    if "T_rep" not in est:
        est["T_rep"] = np.nan
    if "alarm" in est:
        est["alarm"] = est["alarm"].astype(str).str.lower().isin(["true", "1", "1.0"])
    al = al.rename(columns={"v_event": "event", "v_onset_ts": "onset_ts", "v_sensors": "sensors", "v_module": "module"})
    if al.empty:
        al = pd.DataFrame(columns=["ts", "event", "onset_ts", "sensors"])
    return gt, est, al


def from_messages(messages) -> tuple:
    """(topic, payload) 목록(MQTT로 받은 그대로)에서 gt, est, alarm 표를 만든다. 서명 검증은 하지 않는다."""
    import json
    gt, est, al = [], [], []
    for topic, payload in messages:
        try:
            body = json.loads(json.loads(payload)["body"])
        except (ValueError, KeyError, TypeError):
            continue
        v = body["v"]
        if topic.endswith("/gt/tele"):
            gt.append({"ts": body["ts"], "T_true": v.get("T_true"), "attack": v.get("attack")})
        elif topic.endswith("/det/est"):
            est.append({"bin_ts": v["bin_ts"], "T_rep": v.get("T_rep", np.nan), "T_est": v.get("T_est", np.nan),
                        "alarm": bool(v.get("alarm"))})
        elif topic.endswith("/det/alarm"):
            al.append({"ts": body["ts"], **v})
    cols = ["ts", "event", "onset_ts", "sensors"]
    return pd.DataFrame(gt), pd.DataFrame(est), pd.DataFrame(al) if al else pd.DataFrame(columns=cols)
