"""EXP-B 대응 실험. 10초 메시지의 결측과 실시간 QoS 1 전송을 별도로 평가한다."""
import argparse
import math
import secrets
import statistics
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from subprocess import SubprocessError
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from detection.binning import MinuteBinner
from detection.calibrate import load_artifact
from detection.engine import (
    ENV_LOST_MIN,
    POWER_LOST_MIN,
    ChannelWatch,
    StreamingDetector,
)
from detection.evaluate import evaluate
from emulator._simlib import ATTACKS, DAY, FRIDGES
from emulator.runner import INTRA_MODES, TELE_PERIOD_S, TICKS_PER_MIN, VirtualFridge
from emulator.scenario import AttackSpec, build_scenario
from emulator.state import BootCounter
from gateway.collector.integrity import verify
from network.impair.scenario import NetemScenario
from network.metrics import ages

from .pipeline import append_rows, model_record
from .reports import EPISODE_FIELDS
from .runtime import ROOT

PROFILES = ROOT / "network" / "impair" / "scenarios"
RATES = (0, 1, 5, 10, 20)
CORE = ("offset", "multi", "defrost_replay", "compoff_replay")
TARGETS = ("env_only", "both")
WARMUP, DURATION = 240, 90
MINUTE = 60_000


@dataclass(frozen=True)
class Case:
    scenario: str
    target: str
    profile: NetemScenario
    intra: str = "hold"
    noise: float = 0.0
    burst_ticks: int = 1
    fridge_index: int = 0
    random_start: bool = False

    @property
    def fridge_id(self):
        return f"fr{self.fridge_index + 1:02}"

    def window_start(self, seed):
        # 손실 난수열과 분리하고 같은 시드의 모든 조건과 대조군에 공유한다.
        return DAY + int(np.random.default_rng([seed, 137]).integers(DAY)) if self.random_start else DAY


def cases(mode, targets, rates, intra="hold", noise=0.0, burst_ticks=(1,), edge_delay_ms=None):
    if mode == "edge":
        base = NetemScenario.load(PROFILES / "delay_freshness_edge.yaml")
        profiles = (replace(base, delay_ms=5000, jitter_ms=1000), base,
                    replace(base, delay_ms=35000, jitter_ms=2000))
        selected = [Case("B-06", "env_only", p) for p in profiles
                    if edge_delay_ms is None or p.delay_ms == edge_delay_ms]
        if edge_delay_ms is not None and len(selected) != 1:
            raise ValueError("선택한 B-06 지연 조건과 YAML 설정이 일치하지 않습니다")
        return selected
    result = []
    for rate in rates:
        profile = NetemScenario.load(PROFILES / f"loss_{rate:02}.yaml")
        if (profile.loss_pct, profile.delay_ms, profile.jitter_ms) != (rate, 0, 0):
            raise ValueError(f"손실률 {rate}% 프로파일 불일치")
        for target in targets:
            scenario = "B-07" if target == "both" else f"B-{RATES.index(rate):02}"
            for ticks in burst_ticks:
                result.append(Case("B-09" if mode == "replay" else scenario, target, profile,
                                   intra, noise, ticks))
    return result


def trajectory(kind, seed, start=DAY, fridge_index=0):
    # 전날 기록이 필요한 시나리오도 같은 물리 시각에서 시작한다.
    spec = None if kind == "none" else AttackSpec(kind, start)
    data = build_scenario(start + DURATION, seed, FRIDGES[fridge_index], attack=spec)
    return data.tail(WARMUP + DURATION).reset_index(drop=True)


def keep_mask(seed, minutes, case):
    # 1틱 조건은 기존 독립 드롭 난수열을 그대로 사용한다.
    shape = (2, minutes, TICKS_PER_MIN)
    probability = case.profile.loss_pct / 100
    if case.burst_ticks == 1:
        keep = np.random.default_rng(seed).random(shape) >= probability
    else:
        keep = np.ones(shape, dtype=bool)
        for channel in range(2):
            rng = np.random.default_rng([seed, channel, case.burst_ticks])
            drop_bursts(keep[channel].reshape(-1), case.burst_ticks, probability, rng)
    if case.target == "env_only":
        keep[1] = True
    return keep


def drop_bursts(keep, ticks, probability, rng):
    """분 경계와 무관하게 N틱을 연속으로 지우고 구간 사이에 최소 한 틱을 남긴다."""
    # 정수 묶음으로 인한 편향을 피하려고 소수 부분만큼의 확률로 한 묶음을 더 뺀다.
    # 같은 난수와 시작점 순서를 쓰므로 높은 손실률은 낮은 손실률의 구간을 포함한다.
    remaining = math.floor(len(keep) * probability / ticks + rng.random())
    if not remaining:
        return
    for begin in rng.permutation(len(keep) - ticks + 1):
        end = begin + ticks
        if keep[max(0, begin - 1):end + 1].all():
            keep[begin:end] = False
            remaining -= 1
            if not remaining:
                return
    raise ValueError("연속 손실 구간을 배치할 수 없습니다")


def ideal_trace(data, seed, intra="hold", noise=0.0, fridge_id="fr01"):
    """B-09는 순서와 지연이 일정하므로 원본의 검증 결과를 모든 부분열에서 공유한다."""
    keys = {f"lab01/{fridge_id}/{node}": secrets.token_bytes(32) for node in ("env", "pwr")}
    codes = np.empty((2, len(data), TICKS_PER_MIN), dtype=object)
    values, last = np.empty_like(codes), {}
    period = TELE_PERIOD_S * 1000
    with TemporaryDirectory() as tmp:
        fridge = VirtualFridge("lab01", fridge_id, data, keys, BootCounter(tmp),
                               publish_gt=False, seed=seed, intra=intra, noise=noise)
        for tick in range(fridge.n_ticks):
            ts = tick * period
            minute, slot = divmod(tick, TICKS_PER_MIN)
            for msg in fridge.tick(tick, ts):
                code, body = verify(msg.topic, msg.payload, keys, last, now_ms=ts + period)
                if code not in ("ok", "late"):
                    raise ValueError(f"에뮬레이터 기준 표본 검증 실패 ({code})")
                last[body["id"]] = body["boot"], body["seq"]
                channel = 0 if msg.topic.endswith("/env/tele") else 1
                codes[channel, minute, slot] = code
                values[channel, minute, slot] = body["v"]
    return values, codes


def replay_input(values, usable):
    """남은 메시지만 실제 탐지기의 UTC 분 집계기에 넣는다. 빈 분도 유지한다."""
    bins = MinuteBinner()
    bins.next_min = 0
    for channel, node in enumerate(("env", "pwr")):
        for minute, slot in zip(*np.nonzero(usable[channel])):
            ts = int(minute) * MINUTE + int(slot) * TELE_PERIOD_S * 1000
            bins.add(node, ts, values[channel, minute, slot])
    rows = bins.close(values.shape[1] * MINUTE + bins.grace_ms)
    return pd.DataFrame([row for _, row in rows], dtype=float)


def score(artifact, data, frame, start, prefixes=None, *, closed_at=None):
    """detection replay와 같은 엔진에 연속된 분을 넣고 경보 이벤트까지 평가한다."""
    def alarm_time(i):
        return closed_at[i] if closed_at is not None else start + (i + 1) * MINUTE

    engine = StreamingDetector(artifact)
    gt = data[["T_true", "attack"]].copy()
    gt["ts"] = start + np.arange(len(gt)) * MINUTE
    estimates, alarms = [], []
    # 첫 239분의 실제 입력이 같을 때만 상태를 이어 쓰고 경계 직전 분부터 다시 계산한다.
    split = WARMUP - 1
    key = frame.iloc[:split].to_numpy().tobytes() if prefixes is not None else None
    first = 0
    if prefixes is not None and key in prefixes:
        state, estimates, alarms = deepcopy(prefixes[key])
        engine.load_state(state)
        first = split
    for i, values in enumerate(frame.iloc[first:].itertuples(index=False), first):
        if prefixes is not None and i == split and key not in prefixes:
            prefixes[key] = deepcopy((engine.state_dict(), estimates, alarms))
        ts = start + i * MINUTE
        res = engine.process(ts, values.T, values.P, values.W, values.Ta)
        if res is None:
            continue
        estimates.append((ts, res.T_rep, res.T_est, res.alarm))
        alarms.extend(dict(event, ts=alarm_time(i)) for event in res.events)
    if not estimates:
        raise ValueError("전력 입력이 없어 평가할 수 없습니다")
    est = pd.DataFrame(estimates, columns=["bin_ts", "T_rep", "T_est", "alarm"])
    # 탐지 서비스처럼 첫 추정 전부터 두 채널을 독립적으로 감시한다.
    for watch, values in ((ChannelWatch(POWER_LOST_MIN, "power_lost"), frame.W),
                          (ChannelWatch(ENV_LOST_MIN, "env_lost"), frame["T"])):
        for i, value in enumerate(values):
            event = watch.step(start + i * MINUTE, pd.notna(value))
            if event:
                alarms.append(dict(watch.event(event), ts=alarm_time(i)))
    window = None
    if gt["attack"].isna().all():
        window = (start + WARMUP * MINUTE, start + len(gt) * MINUTE)
    result = evaluate(gt, est, pd.DataFrame(alarms), control_window=window)
    summary = result["summary"]
    episode = result["episodes"][0] if result["episodes"] else {}
    error = est.set_index("bin_ts").T_est - gt.set_index("ts").T_true
    return dict(rmse_est=math.sqrt((error ** 2).mean()),
                false_alarms=summary["false_alarms"], aftermath_alarms=summary["aftermath_alarms"],
                false_alarms_per_day=summary["false_alarms_per_day"],
                minutes_evaluated=summary["minutes_evaluated"],
                env_lost_alarms=summary["env_lost_alarms"],
                power_lost_alarms=summary["power_lost_alarms"],
                control_alarms=summary["control_alarms"], control_detected=summary["control_detected"],
                **{k: episode.get(k) for k in EPISODE_FIELDS})


def label(case, kind, seed, trial):
    p = case.profile
    truth = ATTACKS[kind][2] if kind != "none" else None
    return {"intra": case.intra, "noise": case.noise,
            "loss_model": ("iid" if case.burst_ticks == 1 else "burst") if case.scenario == "B-09" else "netem",
            "burst_ticks": case.burst_ticks if case.scenario == "B-09" else None,
            "scenario_id": case.scenario, "loss_pct": p.loss_pct, "delay_ms": p.delay_ms,
            "jitter_ms": p.jitter_ms, "impair_target": case.target, "cps_attack": kind,
            "random_start": case.random_start, "window_start_sim_min": case.window_start(seed),
            "fridge_id": case.fridge_id, "trial": trial, "seed": seed, "sensors_true": "T+P" if truth == "TP" else truth}


@lru_cache(maxsize=1)
def model(path):
    return load_artifact(path)


def replay_group(task, prefixes=None):
    path, kind, seed, trial, profiles = task
    first = profiles[0]
    start = first.window_start(seed)
    data = trajectory(kind, seed, start, first.fridge_index)
    values, codes = ideal_trace(data, seed, first.intra, first.noise, first.fridge_id)
    rows, cache = [], {}
    with threadpool_limits(limits=1):
        for case in profiles:
            keep = keep_mask(seed, len(data), case)
            usable = keep & (codes == "ok")
            counts = usable.sum(axis=2)
            if case.intra == "hold":
                # 같은 값의 중복 덧셈으로 생기는 반올림 차이를 피하고 이전 대조군과 맞춘다.
                usable &= usable.cumsum(axis=2) == 1
            frame = replay_input(values, usable)
            key = frame.to_numpy().tobytes()
            if key not in cache:
                cache[key] = score(model(path), data, frame, (start - DAY) * MINUTE, prefixes)
            expected = len(data) * TICKS_PER_MIN
            received = codes[keep]
            late, stale = (int((received == code).sum()) for code in ("late", "stale"))
            accepted = (keep & (codes != "stale")).sum(axis=(1, 2))
            rows.append(dict(**label(case, kind, seed, trial), mode="replay", view="online",
                             clock="ideal", msg_received_ratio=int(accepted.sum()) / (2 * expected),
                             env_received=int(accepted[0]), pwr_received=int(accepted[1]),
                             env_missing_min=int((counts[0] == 0).sum()),
                             pwr_missing_min=int((counts[1] == 0).sum()),
                             late=late, stale_drops=stale, late_ratio=late / len(received) if len(received) else None,
                             stale_ratio=stale / len(received) if len(received) else None, **cache[key]))
    return rows


def replay_trial(tasks):
    # 같은 시드와 모델 안에서만 예열 상태를 공유한다.
    prefixes = {}
    return [row for task in tasks for row in replay_group(task, prefixes)]


def paired_deltas(group, baseline):
    """같은 냉장고·시드의 0% 값을 먼저 뺀 뒤 지표별로 유효한 쌍만 요약한다."""
    reference = {(r["fridge_id"], r["seed"]): r for r in baseline}
    out = {}
    for field in ("MAE_restored", "MAE_restored_all", "delay_min", "delay_obs_min"):
        deltas = []
        for row in group:
            base = reference.get((row["fridge_id"], row["seed"]))
            if base is None:
                continue
            value, zero = row.get(field), base.get(field)
            if value is not None and zero is not None and math.isfinite(value) and math.isfinite(zero):
                deltas.append(value - zero)
        out[f"delta_{field}_median"] = statistics.median(deltas) if deltas else None
        out[f"delta_{field}_mean"] = statistics.mean(deltas) if deltas else None
        out[f"delta_{field}_n"] = len(deltas)
    return out


def sample_ages(samples):
    """회차별 분위수를 평균하지 않고 같은 조건의 표본을 채널별로 모은다."""
    result = {}
    for role in ("", "env", "pwr"):
        values = [age for sample in samples for node, times in sample.items()
                  if not role or node == role for age in times]
        prefix = role + "_" if role else ""
        result[prefix + "age_samples"] = len(values)
        result.update({prefix + k: v for k, v in ages(values).items()
                       if k in ("age_median_ms", "age_p95_ms", "age_max_ms")})
    return result


def summarize(rows, *, by_kind=False):
    keys = ("mode", "scenario_id", "view", "impair_target", "loss_pct", "delay_ms", "jitter_ms")
    keys += ("fridge_id", "random_start", "intra", "noise", "loss_model", "burst_ticks")
    if by_kind:
        keys += ("cps_attack",)
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row[k] for k in keys)].append(row)
    for key, group in groups.items():
        detected = [r["detected"] for r in group if r["detected"] is not None]
        out = dict(zip(keys, key), trials=len(group), episodes=len(detected), hits=sum(detected),
                   detection_rate=statistics.mean(detected) if detected else None)
        for field in ("msg_received_ratio", "late_ratio", "stale_ratio", "delay_min", "alert_delay_min",
                      "MAE_reported", "MAE_restored", "MAE_reported_all", "MAE_restored_all",
                      "reported_min", "restored_min", "delay_obs_min"):
            values = [r[field] for r in group if r.get(field) is not None and math.isfinite(r[field])]
            fn = statistics.mean if field.endswith("ratio") else statistics.median
            out[field] = fn(values) if values else None
            out[field + "_n"] = len(values)
        for field in ("alarm_before", "control_detected", "power_lost_alarms", "env_lost_alarms", "control_alarms"):
            values = [r[field] for r in group if r.get(field) is not None]
            out[field] = sum(values) if values else None
            out[field + "_n"] = len(values)
            if field in ("alarm_before", "control_detected"):
                out[field + "_rate"] = statistics.mean(values) if values else None
        if "_ages" in group[0]:
            out.update(sample_ages([r["_ages"] for r in group]))
        if by_kind:
            # 실시간 환경 채널 실험만 손실률에 따라 시나리오 번호도 달라진다.
            ref = dict(zip(keys, key), loss_pct=0)
            if ref["scenario_id"] in ("B-01", "B-02", "B-03", "B-04"):
                ref["scenario_id"] = "B-00"
            baseline = () if ref["scenario_id"] == "B-06" else groups.get(tuple(ref[k] for k in keys), ())
            out.update(paired_deltas(group, baseline))
        yield out


def run(args, artifact):
    profiles = cases(args.mode, args.targets, args.rates, args.intra, args.noise, args.burst_ticks,
                     args.edge_delay_ms)
    model.cache_clear()
    records = []
    tasks = []
    for index in range(args.fridges):
        selected = [replace(p, fridge_index=index, random_start=args.random_start) for p in profiles]
        path = args.models / f"fr{index + 1:02}.joblib" if args.models else artifact
        if args.models and not path.is_file():
            raise ValueError(f"냉장고별 모델이 없습니다 ({path})")
        records.append(model_record(selected[0].fridge_id, path, args.models is None and args.artifact is None))
        tasks.extend((path, kind, args.seed + i, i + 1, selected)
                     for i in range(args.trials) for kind in args.kinds)
    args.output.mkdir(parents=True, exist_ok=False)
    append_rows(args.output / "models.csv", records)
    rows = []

    def save(batch):
        append_rows(args.output / "impairment_episodes.csv",
                    [{k: v for k, v in row.items() if k != "_ages"} for row in batch])
        rows.extend(batch)

    if args.mode == "replay":
        trials = [tasks[i:i + len(args.kinds)] for i in range(0, len(tasks), len(args.kinds))]
        if args.jobs == 1:
            for trial in trials:
                save(replay_trial(trial))
        else:
            with ProcessPoolExecutor(max_workers=args.jobs) as pool:
                for batch in pool.map(replay_trial, trials):
                    save(batch)
    else:
        from .live_loss import live_group
        for task in tasks:
            for batch in live_group(task):
                save(batch)
    append_rows(args.output / "summary.csv", list(summarize(rows)))
    append_rows(args.output / "summary_by_kind.csv", list(summarize(rows, by_kind=True)))
    print(f"{len(rows)}행 저장 · {args.output}")


def main(argv):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", required=True, type=Path)
    cli.add_argument("--random-start", action="store_true", help="시드별로 둘째 날의 시작 분을 선택")
    cli.add_argument("--fridges", type=int, choices=range(1, len(FRIDGES) + 1), default=1)
    models = cli.add_mutually_exclusive_group()
    models.add_argument("--models", type=Path, help="냉장고별 fr01.joblib 등이 있는 폴더")
    models.add_argument("--artifact", type=Path, help="직접 학습한 fr01 모델")
    cli.add_argument("--mode", choices=("replay", "live", "edge"), default="replay")
    cli.add_argument("--edge-delay-ms", type=int, choices=(5000, 20000, 35000),
                     help="edge에서 실행할 지연 조건 하나(ms). 생략하면 세 조건을 모두 실행")
    cli.add_argument("--intra", choices=INTRA_MODES, default="hold")
    cli.add_argument("--noise", type=float, help="interp 잡음 배율 (기본 1)")
    cli.add_argument("--burst-ticks", type=int, nargs="+", default=[1],
                     help="B-09 손실 길이. 1은 독립 손실, 2 이상은 연속 손실")
    cli.add_argument("--trials", type=int, default=30)
    cli.add_argument("--seed", type=int, default=2026)
    cli.add_argument("--jobs", type=int, default=1)
    cli.add_argument("--targets", nargs="+", choices=TARGETS, default=["env_only"])
    cli.add_argument("--rates", type=int, nargs="+", choices=RATES, default=RATES)
    cli.add_argument("--kinds", nargs="+", choices=(*CORE, "none", "spike", "drift", "defrost_freeze"),
                     default=(*CORE, "none"))
    args = cli.parse_args(argv)
    if args.fridges > 1 and not args.models:
        cli.error("여러 냉장고를 시험하려면 --models를 지정하세요")
    if args.edge_delay_ms is not None and args.mode != "edge":
        cli.error("--edge-delay-ms는 --mode edge에서만 지원합니다")
    if args.noise is None:
        args.noise = 1.0 if args.intra == "interp" else 0.0
    if not math.isfinite(args.noise) or args.noise < 0 or (args.intra == "hold" and args.noise):
        cli.error("잡음 배율은 유한한 음이 아닌 수이며 hold에서는 0이어야 합니다")
    if args.mode != "replay" and (args.intra != "hold" or args.burst_ticks != [1]):
        cli.error("보간과 연속 드롭은 B-09 replay에서만 지원합니다")
    if min(args.burst_ticks) < 1 or max(args.burst_ticks) >= (WARMUP + DURATION) * TICKS_PER_MIN:
        cli.error("손실 길이는 1틱 이상, 실험 전체 길이 미만이어야 합니다")
    if min(args.jobs, args.trials) < 1 or args.seed < 0:
        cli.error("반복·병렬 수는 양수, 시드는 0 이상이어야 합니다")
    if any(len(v) != len(set(v)) for v in (args.kinds, args.rates, args.targets, args.burst_ticks)):
        cli.error("같은 조건을 중복 지정할 수 없습니다")
    if args.output.exists():
        cli.error("새 출력 디렉터리를 지정하세요")
    try:
        if args.mode != "replay":
            from .live_loss import preflight
            preflight(args)
        with TemporaryDirectory(prefix="bft-loss-") as tmp:
            artifact = args.artifact
            if artifact is None and args.models is None:
                from detection.__main__ import main as detection
                artifact = Path(tmp) / "fr01.joblib"
                with threadpool_limits(limits=1):
                    detection(["calibrate", "--sim", "0", "--quick", "--out", str(artifact)])
            run(args, artifact)
    except (OSError, ValueError, RuntimeError, SubprocessError) as exc:
        cli.error(str(exc))
    return 0
