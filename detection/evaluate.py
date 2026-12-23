"""탐지 성능 평가: 정답(gt/tele)과 탐지 결과(det/est, det/alarm)를 비교한다.

네트워크 실험(#8)에서 조건(패킷 손실, 지연, 보안 설정 등)마다 같은 지표를 계산하기 위한 도구다.
지표 정의는 simulation/step3_evaluate.py와 맞췄다.

- 공격 구간: gt의 `attack`이 null이 아닌 연속 구간 (분 단위)
- 탐지 지연(`delay_min`): 공격 시작 ~ 그 이후 첫 경보가 시작된 1분 구간까지 [분]. 공격 구간 안에 경보가 없으면 미탐
- 알림 지연(`alert_delay_min`): 공격 시작 ~ 경보가 나간 시각 [분, 소수]. 탐지 지연 + 그 구간이 끝나기까지의 1분
  + 늦은 표본을 기다린 시간(규약 v1.5)이다 (#208)
- 오경보: 공격 구간 밖에서 시작된 경보 (하루당 횟수). 공격 종료 후 60분 안의 경보는 `aftermath_alarms`로 따로 세고,
  그 60분은 하루당 횟수의 분모에서도 뺀다 (#208)
- 추정값(det/est)이 하나도 없는 기록: 두절 경보만 세고, 평가한 분은 0, 하루당 오경보는 None으로 둔다 (#208)
- 복원 오차: 공격 구간에서 경보가 켜진 분의 |T_est - T_true| 평균 (보고값 오차 |T_rep - T_true|와 비교)
  (`MAE_*`). 미탐이 많은 조건이 좋아 보이지 않도록, 경보와 관계없이 공격 구간 전체로 잰 값(`MAE_*_all`)도 함께 낸다.
  값이 빈 분은 빼고 평균하므로, 실제로 쓴 분 수(`reported_min`, `restored_min`)를 같이 본다
- 관측 지연(`delay_obs_min`): 탐지했으면 탐지 지연, 미탐이면 공격 길이. `detected`와 함께 중도절단 자료로 쓴다
- 공격 전부터 켜져 있던 경보(`alarm_before`): 새 경보가 없어 미탐으로 세는 회차를 구별한다
- 대조군: 공격이 없는 기록에서 `control_window`로 준 구간 안에 시작된 경보 수 (`control_alarms`, `control_detected`).
  같은 시드의 공격 회차와 비교해, 공격이 없어도 울렸을 경보를 가려낸다
- 결측 복원: gt.attack == "missing" 구간에서 T_rep이 없는 분의 |T_est - T_true|
- 6°C 여유: 실제 온도가 처음 6°C를 넘은 분 - 첫 경보가 나간 시각 (`margin_6c_min`, 음수면 넘은 뒤 경보). 기다린 시간도 여유에서 뺀다
"""
from __future__ import annotations

import time
from urllib.error import HTTPError

import numpy as np
import pandas as pd

MIN = 60_000
AFTERMATH_MIN = 60   # 공격 종료 후 이 시간 안에 시작된 경보는 오경보와 따로 센다
DET_WAIT_MS = 300_000   # det/*가 구간 끝보다 늦게 나갈 수 있는 여유 (탐지기 기본 대기 90초 + 처리 시간)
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


CHANNEL_LOST = ("power_lost", "env_lost")   # 채널 두절 경보. 위변조 판정이 아니다


def alarm_bins(est: pd.DataFrame, alarms: pd.DataFrame) -> list[int]:
    """경보마다 원인이 된 1분 구간(epoch 분). det/alarm에는 구간 시각이 없고, 표본을 기다린 경보의 ts는 발행 시각이라
    60초 넘게 기다리면 ts로 구한 분이 한 칸 밀린다 (#170). 공격 직전 분의 오경보가 탐지로 바뀔 수 있다.

    start는 det/est의 alarm이 꺼졌다가 켜진 분과 짝지어 구한다. 순서를 지키면서 가장 많이 짝짓고, 그중
    기다린 시간의 합이 가장 짧은 쪽을 고른다. 그래야 start나 est 하나가 빠져도 옆 경보의 분을 가져가지 않는다 (#203).
    짝이 없으면 (채널 두절 경보, end, est가 빠진 경우) ts가 구간 끝이라고 보고 1분을 뺀다."""
    bins = [int(m) for m in _minute(alarms["ts"]) - 1]
    if est.empty or "alarm" not in est or "event" not in alarms:
        return bins
    e = est.assign(minute=_minute(est["bin_ts"])).drop_duplicates("minute", keep="last").sort_values("minute")
    on = e["alarm"].fillna(False).to_numpy(bool)
    edges = [int(m) for m in e["minute"].to_numpy()[on & ~np.r_[False, on[:-1]]]]
    module = list(alarms["module"]) if "module" in alarms else [None] * len(alarms)
    rows = sorted((int(ts), i) for i, (ts, ev) in enumerate(zip(alarms["ts"], alarms["event"]))
                  if ev == "start" and module[i] not in CHANNEL_LOST)
    # best[j]: 앞의 j개 구간까지 썼을 때의 (짝 수, -기다린 시간의 합, 짝 목록을 거꾸로 이은 것)
    best = [(0, 0, None)] * (len(edges) + 1)
    for ts, i in rows:
        new = [best[0]]
        for j, m in enumerate(edges):
            pick = max(new[j], best[j + 1], key=lambda x: x[:2])
            wait = ts - (m + 1) * MIN
            if 0 <= wait <= DET_WAIT_MS:
                n, w, pairs = best[j]
                pick = max(pick, (n + 1, w - wait, (i, m, pairs)), key=lambda x: x[:2])
            new.append(pick)
        best = new
    pairs = best[-1][2]
    while pairs:
        i, m, pairs = pairs
        bins[i] = m
    return bins


def _mean_abs(e, g, col, mins):
    """분 목록에서 |추정 - 정답|의 평균과 평균에 쓴 분 수. 값이 있는 분이 하나도 없으면 (None, 0)."""
    x = np.array([abs(e.at[m, col] - g[m]) for m in mins], dtype=float)
    x = x[~np.isnan(x)]
    return (float(x.mean()) if len(x) else None), len(x)


def evaluate(gt: pd.DataFrame, est: pd.DataFrame, alarms: pd.DataFrame, control_window=None) -> dict:
    """gt: ts, T_true, attack / est: bin_ts, T_rep, T_est, alarm / alarms: ts(또는 bin), event, onset_ts, sensors.
    est의 bin_ts는 1분 구간 시작 시각(ms). 경보는 발행 시각이 아니라 원인이 된 구간에 배정한다 (alarm_bins).
    구간이 끝나기까지의 1분과 표본을 기다린 시간(규약 v1.5)은 탐지 여부나 delay_min을 바꾸지 않고
    alert_delay_min과 6°C 여유에만 들어간다.
    control_window: (시작 ms, 끝 ms). 공격이 없는 기록에서 공격 회차와 같은 구간의 경보를 센다 (끝은 포함하지 않음)."""
    segs = attack_segments(gt)
    if control_window is not None and any(s["kind"] != "missing" for s in segs):
        raise ValueError("control_window는 공격이 없는 기록에만 쓴다")
    g = gt.assign(minute=_minute(gt["ts"])).groupby("minute")["T_true"].mean()
    if est.empty:           # 전력이 한 번도 없으면 det/est가 없다
        est = pd.DataFrame(columns=["bin_ts", "T_rep", "T_est", "alarm"])
    e = (est.assign(minute=_minute(est["bin_ts"])).drop_duplicates("minute", keep="last")
         .set_index("minute").sort_index())
    starts = alarms[alarms["event"] == "start"].copy() if not alarms.empty else alarms
    # 채널 두절(power_lost #82, env_lost #154)은 위변조 판정이 아니므로 탐지·오경보와 따로 센다
    module = starts["module"] if "module" in starts else pd.Series(None, index=starts.index, dtype=object)
    lost = {name: int((module == name).sum()) for name in CHANNEL_LOST}
    starts = starts[~module.isin(CHANNEL_LOST)]
    if not starts.empty:
        starts["minute"] = alarm_bins(est, starts)
        starts["sent_min"] = starts["ts"] / MIN         # 경보가 나간 시각
        starts = starts.sort_values(["minute", "ts"])
    first_min = int(e.index.min()) if len(e) else int(g.index.min())
    last_min = int(e.index.max()) if len(e) else int(g.index.max())

    rows = []
    for s in segs:
        if s["kind"] == "missing":
            continue
        hit = starts[(starts["minute"] >= s["start_min"]) & (starts["minute"] < s["end_min"])] if not starts.empty else starts
        delay = int(hit["minute"].iloc[0] - s["start_min"]) if len(hit) else None
        alert = max(delay + 1.0, round(float(hit["sent_min"].iloc[0]) - s["start_min"], 3)) if len(hit) else None
        mins = [m for m in range(s["start_min"], s["end_min"]) if m in e.index and m in g.index]
        al = [m for m in mins if bool(e.at[m, "alarm"])]
        rep_all, rep_n = _mean_abs(e, g, "T_rep", mins)
        est_all, est_n = _mean_abs(e, g, "T_est", mins)
        # 6°C 여유: 실제 온도가 SAFE_LIMIT를 처음 넘은 분 - 첫 경보가 나간 시각 (음수면 넘은 뒤에 경보)
        over = [m for m in range(s["start_min"], s["end_min"]) if m in g.index and g[m] > SAFE_LIMIT]
        cross = over[0] if over else None
        margin = (cross - s["start_min"] - alert) if (cross is not None and alert is not None) else None
        rows.append({
            "attack": s["kind"], "start_min": s["start_min"], "length_min": s["end_min"] - s["start_min"],
            "detected": delay is not None, "delay_min": delay, "alert_delay_min": alert,
            "sensors": hit["sensors"].iloc[0] if len(hit) and "sensors" in hit else None,
            "onset_err_min": (int(_minute([hit["onset_ts"].iloc[0]])[0]) - s["start_min"]) if len(hit) and "onset_ts" in hit else None,
            "MAE_reported": _mean_abs(e, g, "T_rep", al)[0],
            "MAE_restored": _mean_abs(e, g, "T_est", al)[0],
            "MAE_reported_all": rep_all, "reported_min": rep_n,
            "MAE_restored_all": est_all, "restored_min": est_n,
            "delay_obs_min": delay if delay is not None else s["end_min"] - s["start_min"],
            "alarm_before": bool(e.at[s["start_min"] - 1, "alarm"]) if s["start_min"] - 1 in e.index else None,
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
    evaluated = set(range(first_min, last_min + 1)) if len(e) else set()
    normal = evaluated - attack_mins - after
    normal_days = len(normal) / 1440
    in_normal = 0 if starts.empty else int(starts["minute"].isin(normal).sum())    # 추정 범위 밖의 경보는 비율에 넣지 않는다

    control = None
    if control_window is not None and evaluated:        # 추정값이 없으면 경보가 없었다고 할 수 없다
        lo, hi = (int(x) for x in _minute(control_window))
        control = 0 if starts.empty else int(((starts["minute"] >= lo) & (starts["minute"] < hi)).sum())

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
            "false_alarms_per_day": in_normal / normal_days if normal_days else None,
            "minutes_evaluated": len(evaluated),
            "missing_MAE": float(np.mean(miss)) if miss else None,
            "power_lost_alarms": lost["power_lost"],
            "env_lost_alarms": lost["env_lost"],
            "control_alarms": control,
            "control_detected": None if control is None else control > 0,
        },
    }


_UNIT_MS = {"ms": 1, "s": 1000, "m": 60_000, "h": 3_600_000, "d": 86_400_000, "w": 604_800_000}


def flux_time_ms(s: str, now_ms: int | None = None) -> int:
    """Flux 시각 문자열(now(), -7d, -90m, 2026-12-20T00:00:00Z)을 epoch ms로."""
    import re

    now_ms = now_ms if now_ms is not None else time.time_ns() // 1_000_000
    s = s.strip()
    if s in ("now()", "now"):
        return now_ms
    m = re.fullmatch(r"(-?)((?:\d+(?:ms|s|m|h|d|w))+)", s)
    if m:
        total = sum(int(n) * _UNIT_MS[u] for n, u in re.findall(r"(\d+)(ms|s|m|h|d|w)", m.group(2)))
        return now_ms - total if m.group(1) else now_ms + total
    t = pd.Timestamp(s)
    if t.tzinfo is None:
        t = t.tz_localize("UTC")
    return int((t - pd.Timestamp(0, tz="UTC")) // pd.Timedelta(milliseconds=1))


def _rfc3339(ms: int) -> str:
    return pd.Timestamp(ms, unit="ms", tz="UTC").strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _gt_fields(influx, gt_bucket, bucket, node, start, stop) -> pd.DataFrame:
    """정답은 gt bucket에 있다 (#22). 분리 전 데이터는 tele bucket에 있으므로 두 곳을 합친다
    (조회 범위가 분리 시점을 걸쳐도 빠지지 않게). gt bucket이 없으면(404) tele만 본다."""
    frames = []
    if gt_bucket != bucket:
        try:
            frames.append(influx.fields(gt_bucket, "tele", node, start, stop))
        except HTTPError as e:
            if e.code != 404:
                raise
    frames.append(influx.fields(bucket, "tele", node, start, stop))
    frames = [f for f in frames if not f.empty]
    if not frames:
        return pd.DataFrame()
    gt = pd.concat(frames, ignore_index=True)
    return gt.drop_duplicates("ts", keep="first").sort_values("ts").reset_index(drop=True)


def from_influx(influx, site, fridge, start, stop, bucket="tele", gt_bucket="gt", now_ms=None) -> tuple:
    """InfluxDB에서 gt, est, alarm을 읽어 evaluate()의 입력 형식으로 바꾼다.

    시각 기준이 다르다: gt는 10초 구간 시작, det/est·det/alarm은 1분 구간 끝(bin_ts + 60초)이고 늦은 표본을
    기다렸으면 더 늦다 (규약 v1.5). 그래서 det는 1분 늦추고 끝을 DET_WAIT_MS만큼 늘린 범위로 읽은 뒤 구간 시작(est는 bin_ts, 경보는 alarm_bins)이 [start, stop) 안인 것만 남긴다.

    start와 stop은 UTC 분 단위로 내린다. 분 중간에서 자르면 gt에는 그 분의 일부 표본이 남는데 det에서는
    그 분이 빠져서, 실제로 탐지한 공격이 미탐으로 집계된다 (#25 재리뷰). 상대 시각(-3m, now())의 기준도 한 번만 정한다."""
    now_ms = now_ms if now_ms is not None else time.time_ns() // 1_000_000
    t0 = flux_time_ms(start, now_ms) // MIN * MIN
    t1 = flux_time_ms(stop, now_ms) // MIN * MIN
    gt = _gt_fields(influx, gt_bucket or bucket, bucket, f"{site}/{fridge}/gt", _rfc3339(t0), _rfc3339(t1))
    d0, d1 = _rfc3339(t0 + MIN), _rfc3339(t1 + MIN + DET_WAIT_MS)
    est = influx.fields(bucket, "est", f"{site}/{fridge}/det", d0, d1)
    al = influx.fields(bucket, "alarm", f"{site}/{fridge}/det", d0, d1)
    gt = gt.rename(columns={"v_T_true": "T_true", "v_attack": "attack"})
    if "attack" not in gt:
        gt["attack"] = None
    est = est.rename(columns={"v_bin_ts": "bin_ts", "v_T_rep": "T_rep", "v_T_est": "T_est", "v_alarm": "alarm"})
    if "T_rep" not in est:
        est["T_rep"] = np.nan
    if "alarm" in est:
        est["alarm"] = est["alarm"].astype(str).str.lower().isin(["true", "1", "1.0"])
    if "bin_ts" in est:
        est["bin_ts"] = pd.to_numeric(est["bin_ts"])
    whole = est        # 범위 밖 구간의 경보를 가려내려면 자르기 전의 est가 필요하다
    if "bin_ts" in est:
        est = est[(est["bin_ts"] >= t0) & (est["bin_ts"] < t1)].reset_index(drop=True)
    al = al.rename(columns={"v_event": "event", "v_onset_ts": "onset_ts", "v_sensors": "sensors", "v_module": "module"})
    if al.empty:
        al = pd.DataFrame(columns=["ts", "event", "onset_ts", "sensors"])
    else:
        bins = np.asarray(alarm_bins(whole, al), dtype="int64") * MIN
        al = al[(bins >= t0) & (bins < t1)].reset_index(drop=True)
    return gt, est, al


def from_messages(messages) -> tuple:
    """(topic, payload) 목록(MQTT로 받은 그대로)에서 gt, est, alarm 표를 만든다.

    서명은 검증하지 않는다. 이미 검증된 입력(게이트웨이를 거친 기록, 테스트에서 직접 만든 메시지)에만 쓴다.
    QoS 1 재전달로 같은 (id, boot, seq)가 두 번 오면 한 번만 센다."""
    import json
    gt, est, al = [], [], []
    seen = set()
    for topic, payload in messages:
        try:
            body = json.loads(json.loads(payload)["body"])
            key = (body["id"], body["boot"], body["seq"])
        except (ValueError, KeyError, TypeError):
            continue
        if key in seen:
            continue
        seen.add(key)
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
