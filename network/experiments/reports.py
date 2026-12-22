"""#24의 실험 설계 6.1절과 #25 evaluate 필드를 연결한다."""
import math

EPISODE_FIELDS = (
    "start_min", "length_min", "detected", "delay_min", "alert_delay_min", "delay_obs_min", "alarm_before",
    "cross_6c_min", "margin_6c_min", "MAE_reported", "MAE_restored", "MAE_reported_all",
    "MAE_restored_all", "reported_min", "restored_min", "onset_err_min", "sensors",
)


def overhead_rows(label, receiver, selected):
    for topic in selected:
        row = receiver.observations[topic].summary()
        yield dict(**label, sec_mode="hmac", conn_pattern="persistent",
                   node_type=topic.split("/")[-2], payload_bytes=row["payload_bytes_mean"],
                   wire_bytes=None, connect_ms=receiver.connect_ms, e2e_latency_ms=None,
                   esp32_sign_us=None, esp32_power_mw=None, esp32_energy_mj=None, **row)


def episode_rows(label, config, messages, counts):
    from detection.evaluate import attack_segments, evaluate, from_messages
    from emulator._simlib import ATTACKS

    gt, est, alarms = from_messages(messages)
    if gt.empty or est.empty:
        raise ValueError("평가용 정답 또는 탐지 결과가 없습니다")
    # 누락된 분을 미탐으로 계산하지 않는다.
    bins = set(est["bin_ts"])
    groups = gt.groupby(gt["ts"] // 60000 * 60000)
    if (len(bins) != config.minutes or bins != set(groups.groups)
            or not (groups["ts"].nunique() == 6).all()):
        raise ValueError("정답 또는 탐지 결과의 분 구간이 불완전합니다")
    window = None
    if not attack_segments(gt):
        # 같은 YAML의 비공격 냉장고에는 공격 냉장고와 동일한 구간을 적용한다.
        opts = dict(zip(config.options[::2], config.options[1::2]))
        start = min(bins) + int(opts.get("--at", 0)) * 60_000
        window = (start, start + int(opts.get("--attack-len", config.minutes)) * 60_000)
    result = evaluate(gt, est, alarms, control_window=window)
    summary = result["summary"]
    estimates = est.drop_duplicates("bin_ts", keep="last").set_index("bin_ts")["T_est"]
    diff = estimates - groups["T_true"].mean()
    common = dict(**label, loss_pct=0, delay_ms=0, jitter_ms=0, impair_target="none",
                  stale_drops=sum(r["stale"] for r in counts),
                  late_ratio=None, msg_received_ratio=sum(r["ok"] for r in counts) / (12 * config.minutes),
                  rmse_est=math.sqrt((diff ** 2).mean()))
    common.update({k: v for k, v in summary.items() if k != "detected"})
    common["detected_count"] = summary["detected"]
    episodes = result["episodes"]
    if not episodes:
        # missing은 복원 오차만 계산한다. 정상·결측 시나리오도 냉장고별 요약 한 행을 남긴다.
        episodes = [{"attack": s["kind"], "start_min": s["start_min"],
                     "length_min": s["end_min"] - s["start_min"]}
                    for s in attack_segments(gt)] or [{"attack": "none"}]
    for ep in episodes:
        kind = ep["attack"]
        truth = ATTACKS[kind][2] if kind in ATTACKS else None
        row = dict(**common, cps_attack=kind, sensors_true="T+P" if truth == "TP" else truth)
        for k in EPISODE_FIELDS:
            row[k] = ep.get(k)
        yield row
