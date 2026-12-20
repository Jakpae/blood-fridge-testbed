"""EXP-B 대응 실험. 10초 메시지의 결측과 실시간 QoS 1 전송을 별도로 평가한다."""
import argparse
import math
import secrets
import statistics
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from subprocess import SubprocessError
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from detection.calibrate import load_artifact
from detection.engine import StreamingDetector
from detection.evaluate import evaluate
from emulator._simlib import ATTACKS, DAY, FRIDGES
from emulator.runner import TELE_PERIOD_S, TICKS_PER_MIN, VirtualFridge
from emulator.scenario import AttackSpec, build_scenario
from emulator.state import BootCounter
from gateway.collector.integrity import verify
from network.impair.scenario import NetemScenario

from .pipeline import append_rows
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


def cases(mode, targets, rates):
    if mode == "edge":
        base = NetemScenario.load(PROFILES / "delay_freshness_edge.yaml")
        return [Case("B-06", "env_only", p) for p in (
            replace(base, delay_ms=5000, jitter_ms=1000), base,
            replace(base, delay_ms=35000, jitter_ms=2000))]
    result = []
    for rate in rates:
        profile = NetemScenario.load(PROFILES / f"loss_{rate:02}.yaml")
        if (profile.loss_pct, profile.delay_ms, profile.jitter_ms) != (rate, 0, 0):
            raise ValueError(f"손실률 {rate}% 프로파일 불일치")
        for target in targets:
            scenario = "B-07" if target == "both" else f"B-{RATES.index(rate):02}"
            result.append(Case("B-09" if mode == "replay" else scenario, target, profile))
    return result


def trajectory(kind, seed):
    # 전날 기록이 필요한 시나리오도 같은 물리 시각에서 시작한다.
    spec = None if kind == "none" else AttackSpec(kind, DAY)
    data = build_scenario(DAY + DURATION, seed, FRIDGES[0], attack=spec)
    return data.tail(WARMUP + DURATION).reset_index(drop=True)


def keep_mask(seed, minutes, case):
    # 채널마다 독립인 난수열을 같은 시드의 모든 손실률에서 공유한다.
    draws = np.random.default_rng(seed).random((2, minutes, TICKS_PER_MIN))
    keep = draws >= case.profile.loss_pct / 100
    if case.target == "env_only":
        keep[1] = True
    return keep


def ideal_trace(data, seed):
    """B-09는 순서와 지연이 일정하므로 원본의 검증 결과를 모든 부분열에서 공유한다."""
    keys = {f"lab01/fr01/{node}": secrets.token_bytes(32) for node in ("env", "pwr")}
    codes = np.empty((2, len(data), TICKS_PER_MIN), dtype=object)
    values, last = [], {}
    period = TELE_PERIOD_S * 1000
    with TemporaryDirectory() as tmp:
        fridge = VirtualFridge("lab01", "fr01", data, keys, BootCounter(tmp), publish_gt=False, seed=seed)
        for tick in range(fridge.n_ticks):
            ts = tick * period
            minute, slot = divmod(tick, TICKS_PER_MIN)
            sample = {}
            for msg in fridge.tick(tick, ts):
                code, body = verify(msg.topic, msg.payload, keys, last, now_ms=ts + period)
                if code not in ("ok", "late"):
                    raise ValueError(f"에뮬레이터 기준 표본 검증 실패 ({code})")
                last[body["id"]] = body["boot"], body["seq"]
                channel = 0 if msg.topic.endswith("/env/tele") else 1
                codes[channel, minute, slot] = code
                sample.update(body["v"])
            if slot == 0:
                values.append((sample["T"], sample["P"] / 100, sample["W"], sample["Ta"]))
    return pd.DataFrame(values, columns=["T", "P", "W", "Ta"]), codes


def replay_input(values, counts):
    # emulator/runner.py VirtualFridge.tick의 네 입력은 한 분 내 6회 동일하다.
    # 한 건이라도 남으면 평균이 원래 값이고, 전부 빠진 채널만 그 분에 결측이다.
    frame = values.copy()
    frame.loc[counts[0] == 0, ["T", "P"]] = np.nan
    frame.loc[counts[1] == 0, ["W", "Ta"]] = np.nan
    return frame


def score(artifact, data, frame, start):
    """detection replay와 같은 엔진에 연속된 분을 넣고 경보 이벤트까지 평가한다."""
    engine = StreamingDetector(artifact)
    gt = data[["T_true", "attack"]].copy()
    gt["ts"] = start + np.arange(len(gt)) * MINUTE
    estimates, alarms = [], []
    for i, values in enumerate(frame.itertuples(index=False)):
        ts = start + i * MINUTE
        res = engine.process(ts, values.T, values.P, values.W, values.Ta)
        if res is None:
            continue
        estimates.append((ts, res.T_rep, res.T_est, res.alarm))
        alarms.extend(dict(event, ts=ts + MINUTE) for event in res.events)
    if not estimates:
        raise ValueError("전력 입력이 없어 평가할 수 없습니다")
    est = pd.DataFrame(estimates, columns=["bin_ts", "T_rep", "T_est", "alarm"])
    result = evaluate(gt, est, pd.DataFrame(alarms))
    summary = result["summary"]
    episode = result["episodes"][0] if result["episodes"] else {}
    error = est.set_index("bin_ts").T_est - gt.set_index("ts").T_true
    return dict(rmse_est=math.sqrt((error ** 2).mean()),
                false_alarms=summary["false_alarms"], aftermath_alarms=summary["aftermath_alarms"],
                false_alarms_per_day=summary["false_alarms_per_day"],
                minutes_evaluated=summary["minutes_evaluated"],
                **{k: episode.get(k) for k in ("start_min", "length_min", "detected", "delay_min",
                   "cross_6c_min", "margin_6c_min", "MAE_reported", "MAE_restored", "onset_err_min", "sensors")})


def label(case, kind, seed, trial):
    p = case.profile
    truth = ATTACKS[kind][2] if kind != "none" else None
    return {"scenario_id": case.scenario, "loss_pct": p.loss_pct, "delay_ms": p.delay_ms,
            "jitter_ms": p.jitter_ms, "impair_target": case.target, "cps_attack": kind,
            "fridge_id": "fr01", "trial": trial, "seed": seed, "sensors_true": "T+P" if truth == "TP" else truth}


@lru_cache(maxsize=1)
def model(path):
    return load_artifact(path)


def replay_group(task):
    path, kind, seed, trial, profiles = task
    data = trajectory(kind, seed)
    values, codes = ideal_trace(data, seed)
    rows, cache = [], {}
    with threadpool_limits(limits=1):
        for case in profiles:
            keep = keep_mask(seed, len(data), case)
            counts = (keep & (codes == "ok")).sum(axis=2)
            # 동일 에피소드에서 결측 분이 완전히 같을 때만 탐지 계산을 재사용한다.
            key = (counts == 0).tobytes()
            if key not in cache:
                cache[key] = score(model(path), data, replay_input(values, counts), 0)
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


def summarize(rows, *, by_kind=False):
    keys = ("mode", "scenario_id", "view", "impair_target", "loss_pct", "delay_ms", "jitter_ms")
    if by_kind:
        keys += ("cps_attack",)
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row[k] for k in keys)].append(row)
    for key, group in groups.items():
        detected = [r["detected"] for r in group if r["detected"] is not None]
        out = dict(zip(keys, key), trials=len(group), episodes=len(detected), hits=sum(detected),
                   detection_rate=statistics.mean(detected) if detected else None)
        for field in ("msg_received_ratio", "late_ratio", "stale_ratio", "delay_min",
                      "MAE_reported", "MAE_restored"):
            values = [r[field] for r in group if r[field] is not None and math.isfinite(r[field])]
            fn = statistics.mean if field.endswith("ratio") else statistics.median
            out[field] = fn(values) if values else None
            out[field + "_n"] = len(values)
        yield out


def run(args, artifact):
    profiles = cases(args.mode, args.targets, args.rates)
    tasks = [(artifact, kind, args.seed + i, i + 1, profiles)
             for i in range(args.trials) for kind in args.kinds]
    args.output.mkdir(parents=True, exist_ok=False)
    rows = []

    def save(batch):
        append_rows(args.output / "impairment_episodes.csv", batch)
        rows.extend(batch)

    if args.mode == "replay":
        if args.jobs == 1:
            for task in tasks:
                save(replay_group(task))
        else:
            with ProcessPoolExecutor(max_workers=args.jobs) as pool:
                for batch in pool.map(replay_group, tasks):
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
    cli.add_argument("--artifact", type=Path, help="직접 학습한 fr01 모델")
    cli.add_argument("--mode", choices=("replay", "live", "edge"), default="replay")
    cli.add_argument("--trials", type=int, default=30)
    cli.add_argument("--seed", type=int, default=2026)
    cli.add_argument("--jobs", type=int, default=1)
    cli.add_argument("--targets", nargs="+", choices=TARGETS, default=["env_only"])
    cli.add_argument("--rates", type=int, nargs="+", choices=RATES, default=RATES)
    cli.add_argument("--kinds", nargs="+", choices=(*CORE, "none", "spike", "drift", "defrost_freeze"),
                     default=CORE)
    args = cli.parse_args(argv)
    if min(args.jobs, args.trials) < 1 or args.seed < 0:
        cli.error("반복·병렬 수는 양수, 시드는 0 이상이어야 합니다")
    if any(len(v) != len(set(v)) for v in (args.kinds, args.rates, args.targets)):
        cli.error("같은 조건을 중복 지정할 수 없습니다")
    if args.output.exists():
        cli.error("새 출력 디렉터리를 지정하세요")
    try:
        if args.mode != "replay":
            from .live_loss import preflight
            preflight(args)
        with TemporaryDirectory(prefix="bft-loss-") as tmp:
            artifact = args.artifact
            if artifact is None:
                from detection.__main__ import main as detection
                artifact = Path(tmp) / "fr01.joblib"
                with threadpool_limits(limits=1):
                    detection(["calibrate", "--sim", "0", "--quick", "--out", str(artifact)])
            run(args, artifact)
    except (OSError, ValueError, RuntimeError, SubprocessError) as exc:
        cli.error(str(exc))
    return 0
