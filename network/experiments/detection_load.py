"""C-06 게이트웨이 탐지 부하(#231): 냉장고 1, 4, 8대의 탐지기가 같은 순간에 1분 구간을 처리할 때의 시간과 메모리.

냉장고마다 탐지기 프로세스를 하나씩 띄우고(실제 운영과 같다), 24시간 버퍼가 찬 상태에서 서명된 10초 표본
12건(전력 6, 온도 6)을 동시에 넣는다. 서명 검사, 1분 평균, 엔진, 결과 서명, 상태 파일 저장까지 잰다.
MQTT 전송, 브로커, DB, 대시보드는 들어가지 않는다.
"""
import argparse
import csv
import math
import multiprocessing as mp
import os
import pickle
import platform
import queue
import random
import shutil
import statistics
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

import psutil

BUFFER_MIN = 1440
MINUTE = 60_000
START = 1_800_000_000_000 // MINUTE * MINUTE
NODES = ("pwr", "env", "det")
WAIT_S = 600


def service(art, name, folder, boot):
    from detection.service import DetectorService, Signer
    keys = pickle.loads((folder / "keys.pkl").read_bytes())
    det = f"lab01/{name}/det"
    published = []
    # 표본은 미리 만든 시각을 쓰므로 message 시계로 돌린다. 분마다 하는 계산은 wall과 같다.
    out = DetectorService(art, "lab01", name, keys, Signer(det, keys[det], boot),
                          lambda topic, payload, retain: published.append(topic), clock="message", log=None,
                          stall_s=WAIT_S, last_path=folder / "last.json", engine_path=folder / "engine.json")
    return out, published


def prepare(task):
    # 여러 개를 함께 준비하므로 스레드를 하나로 묶는다. 측정하는 탐지기에는 걸지 않는다 (실제 운영과 같게)
    import sklearn.ensemble    # noqa: F401  (OpenMP를 먼저 올려야 제한이 걸린다)
    from threadpoolctl import threadpool_limits
    with threadpool_limits(limits=1):
        return build(*task)


def build(index, root, models, minutes, seed):
    """냉장고 하나의 모델, 24시간을 처리한 탐지기 상태, 측정에 쓸 서명된 표본을 만들어 둔다."""
    from detection.calibrate import calibrate, load_artifact, sim_datasets
    from detection.service import DetectorService    # noqa: F401  (준비 시간을 측정 밖에 둔다)
    from emulator._simlib import FRIDGES
    from emulator.runner import TICKS_PER_MIN, VirtualFridge
    from emulator.scenario import build_scenario
    from emulator.state import BootCounter
    import joblib
    name = f"fr{index + 1:02}"
    folder = Path(root) / name
    folder.mkdir()
    if models:
        load_artifact(Path(models) / f"{name}.joblib")      # 형식을 먼저 확인한다
        shutil.copy(Path(models) / f"{name}.joblib", folder / "model.joblib")
    else:
        joblib.dump(calibrate(*sim_datasets(index, True), {"source": "sim", "plant_index": index, "quick": True}),
                    folder / "model.joblib")
    keys = {f"lab01/{name}/{node}": os.urandom(32) for node in NODES}
    (folder / "keys.pkl").write_bytes(pickle.dumps(keys))
    data = build_scenario(BUFFER_MIN + minutes + 1, seed + index, FRIDGES[index])
    fridge = VirtualFridge("lab01", name, data, keys, BootCounter(folder / "boot"), publish_gt=False,
                           seed=seed + index, intra="interp", noise=1)
    feed = [[(m.topic, m.payload) for k in range(i * TICKS_PER_MIN, (i + 1) * TICKS_PER_MIN)
             for m in fridge.tick(k, START + k * MINUTE // TICKS_PER_MIN)] for i in range(BUFFER_MIN + minutes + 1)]
    detector, _ = service(load_artifact(folder / "model.joblib"), name, folder, 1)
    detector.state_every_min = 10 ** 9          # 준비하는 동안에는 마지막에 한 번만 저장한다
    for messages in feed[:BUFFER_MIN + 1]:      # 마지막 분은 다음 분의 표본이 와야 닫힌다
        for message in messages:
            detector.on_message(*message)
    detector.save_engine()
    # 마지막 분(BUFFER_MIN)은 닫히지 않아 저장한 상태에 없다. 측정할 때 다시 넣어야 빈 구간이 생기지 않으므로,
    # 그 표본을 재전송으로 거부하지 않게 받은 기록을 지운다.
    (folder / "last.json").unlink(missing_ok=True)
    (folder / "feed.pkl").write_bytes(pickle.dumps(feed[BUFFER_MIN:]))
    return name


def peak_mb():
    info = psutil.Process().memory_info()
    if hasattr(info, "peak_wset"):
        return info.peak_wset / 2 ** 20
    import resource
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / (2 ** 20 if sys.platform == "darwin" else 2 ** 10)


def worker(name, root, barrier, results):
    try:
        from detection.calibrate import load_artifact
        source, folder = Path(root) / name, Path(root) / f"run-{os.getpid()}"
        shutil.copytree(source, folder)
        first, *feed = pickle.loads((folder / "feed.pkl").read_bytes())
        detector, published = service(load_artifact(folder / "model.joblib"), name, folder, 2)
        assert detector.resumed and len(detector.engine.cols["ts"]) == BUFFER_MIN, "24시간 버퍼가 차지 않았다"
        for message in first:                # 저장한 상태에 이어지는 분. 첫 측정에서 이 분이 닫힌다
            detector.on_message(*message)
        times = []
        barrier.wait(WAIT_S)
        cpu = time.process_time()
        for messages in feed:
            barrier.wait(WAIT_S)             # 모든 탐지기가 같은 순간에 시작한다
            start = time.perf_counter()
            for message in messages:
                detector.on_message(*message)
            times.append((time.perf_counter() - start) * 1000)
        cpu = (time.process_time() - cpu) * 1000 / len(feed)
        estimates = sum(topic.endswith("/det/est") for topic in published)
        assert detector.minutes == estimates == len(feed) and set(detector.verdicts) == {"ok"}, "표본을 모두 처리하지 못했다"
        assert detector.filler == 0 and max(list(detector.engine.cols["W_miss"])[-len(feed):]) == 0, "빈 구간이 섞였다"
        results.put((name, times, cpu, peak_mb(), estimates))
        shutil.rmtree(folder)
    except BaseException as exc:
        barrier.abort()                      # 남은 탐지기가 기다리지 않게 한다
        results.put((name, repr(exc)))
        raise


def trial(names, root):
    context = mp.get_context("spawn")
    barrier, results = context.Barrier(len(names)), context.Queue()
    workers = [context.Process(target=worker, args=(name, str(root), barrier, results)) for name in names]
    out, dead = [], False
    try:
        for process in workers:
            process.start()
        while len(out) < len(workers):
            try:
                out.append(results.get(timeout=5))
            except queue.Empty:
                if dead:                     # 강제 종료(메모리 부족 등)는 결과를 남기지 않는다
                    raise RuntimeError(f"탐지기가 결과 없이 끝났다: 종료 코드 {[p.exitcode for p in workers]}") from None
                dead = any(process.exitcode for process in workers)
        for process in workers:
            process.join()
    finally:
        for process in workers:
            if process.is_alive():
                process.terminate()
                process.join()
    errors = [r for r in out if len(r) == 2]
    if errors:
        raise RuntimeError(f"탐지기 실행 실패: {errors}")
    return sorted(out)


def percentile(values, p):
    return sorted(values)[math.ceil(len(values) * p / 100) - 1]


def summarize(streams, runs):
    """runs: 회차마다 [(이름, 분별 ms, 분당 CPU ms, 최대 메모리, 발행 수)]."""
    single = [t for run in runs for r in run for t in r[1]]
    slowest = [max(minute) for run in runs for minute in zip(*(r[1] for r in run))]
    cpu = [sum(r[2] for r in run) for run in runs]
    return dict(streams=streams, runs=len(runs), minutes=len(slowest),
                one_p50_ms=statistics.median(single), one_p95_ms=percentile(single, 95), one_max_ms=max(single),
                all_p50_ms=statistics.median(slowest), all_p95_ms=percentile(slowest, 95), all_max_ms=max(slowest),
                cpu_ms_per_min=statistics.fmean(cpu), one_core_percent=statistics.fmean(cpu) / MINUTE * 100,
                memory_each_mb=max(r[3] for run in runs for r in run),
                memory_total_mb=max(sum(r[3] for r in run) for run in runs))


def main(argv):
    from .expc import cpu_name
    cli = argparse.ArgumentParser(prog="network.experiments detection-load", description=__doc__)
    cli.add_argument("--output", type=Path, required=True)
    cli.add_argument("--streams", type=int, nargs="+", choices=range(1, 9), default=[1, 4, 8])
    cli.add_argument("--minutes", type=int, default=200, help="회차마다 재는 분 수")
    cli.add_argument("--repeat", type=int, default=3)
    cli.add_argument("--models", type=Path, help="fr01.joblib 등이 있는 폴더. 없으면 짧게 학습한다 (대당 약 20초)")
    cli.add_argument("--jobs", type=int, default=min(4, os.cpu_count() or 1), help="준비 작업의 동시 실행 수")
    cli.add_argument("--seed", type=int, default=2026)
    args = cli.parse_args(argv)
    if args.output.exists() or min(args.minutes, args.repeat, args.jobs) < 1 or args.seed < 0:
        cli.error("새 출력 폴더와 양수의 분·반복·작업 수를 지정하세요")
    streams = sorted(set(args.streams))
    before = psutil.cpu_percent(1)
    if before > 20:
        print(f"주의: 다른 작업이 CPU를 {before:.0f}% 쓰고 있다. 결과가 느리게 나올 수 있다", file=sys.stderr)
    order = [n for i in range(args.repeat) for n in random.Random(args.seed + i).sample(streams, len(streams))]
    runs = {n: [] for n in streams}
    with TemporaryDirectory(prefix="bft-load-") as root:
        tasks = [(i, root, args.models, args.minutes, args.seed) for i in range(max(streams))]
        with ProcessPoolExecutor(args.jobs, mp_context=mp.get_context("spawn")) as pool:
            names = list(pool.map(prepare, tasks))
        print("준비 끝, 측정 시작", file=sys.stderr, flush=True)
        for n in order:
            runs[n].append(trial(names[:n], root))
    rows = [dict(row, run=i, stream=r[0], minute=m, ms=t) for n in streams for row in [dict(streams=n)]
            for i, run in enumerate(runs[n], 1) for r in run for m, t in enumerate(r[1], 1)]
    machine = dict(cpu_name=cpu_name(), logical_cpus=os.cpu_count(), system=platform.system(),
                   architecture=platform.machine(), python=platform.python_version(),
                   memory_gb=round(psutil.virtual_memory().total / 2 ** 30, 1), cpu_percent_before=before)
    table = [dict(summarize(n, runs[n]), **machine) for n in streams]
    args.output.mkdir(parents=True)
    for name, data in (("minutes", rows), ("summary", table)):
        with (args.output / f"{name}.csv").open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(data[0]))
            writer.writeheader()
            writer.writerows(data)
    print("대수  1대 중앙값/95%/최대 ms   전체 끝남 중앙값/95%/최대 ms   CPU(코어 1개)  메모리 1대/합계 MB")
    for r in table:
        print(f"{r['streams']:>3}   {r['one_p50_ms']:6.1f} {r['one_p95_ms']:6.1f} {r['one_max_ms']:6.1f}     "
              f"{r['all_p50_ms']:6.1f} {r['all_p95_ms']:6.1f} {r['all_max_ms']:6.1f}          "
              f"{r['one_core_percent']:.2f}%       {r['memory_each_mb']:.0f} / {r['memory_total_mb']:.0f}")
    return 0
