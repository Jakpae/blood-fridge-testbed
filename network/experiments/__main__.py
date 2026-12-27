"""임시 로컬 브로커에서 기본 측정 또는 YAML 시나리오를 실행한다."""
import argparse
import asyncio
import csv
import io
import os
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from network.metrics import topics

from .runtime import HOST, PYTHON, ROOT, broker, child, emulator


def parse_result(output, expected):
    rows = list(csv.DictReader(io.StringIO(output.decode("utf-8"))))
    if sorted(row["topic"] for row in rows) != sorted(topics("lab01", "fr01")):
        raise RuntimeError("계측 결과에 두 노드가 모두 필요합니다")
    for row in rows:
        unique = int(row["samples"]) - int(row["duplicates"])
        row["expected"] = expected
        row["complete"] = int(unique == expected and int(row["duplicates"]) == 0
                              and int(row["invalid"]) == 0
                              and int(row["seq_missing"]) == 0)
    return rows


async def trial(args, folder, keys):
    expected = args.minutes * 6
    async with (
        broker(args.mosquitto, folder) as port,
        child(*PYTHON, "network", "observe", "--host", HOST, "--port", port,
              "--clock", "message", "--limit", str(2 * expected),
              "--seconds", str(args.timeout),
              stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE) as observer,
    ):
        # SUBACK이 오기 전에 발행하면 첫 표본이 누락될 수 있다.
        if (await observer.stderr.readline()).decode("utf-8").strip() != "구독 준비 완료":
            raise RuntimeError("구독 준비 실패")
        await emulator("--broker", HOST, "--port", port, "--no-gt", "--speed", "0",
                       "--start", args.start, "--seed", str(args.seed),
                       "--duration-min", str(args.minutes), "--keys-file", str(keys),
                       "--state-dir", str(folder / "state"))
        output, _ = await observer.communicate()
        if observer.returncode:
            raise RuntimeError("계측 실패")
        return parse_result(output, expected)


async def run(args):
    writer = None
    complete = True
    with TemporaryDirectory(prefix="bft-baseline-") as tmp:
        folder = Path(tmp)
        keys = folder / ".env"
        async with asyncio.timeout(args.timeout):
            await emulator("keygen", "--out", str(keys))
        for index in range(1, args.repeat + 1):
            async with asyncio.timeout(args.timeout + 10):
                rows = await trial(args, folder, keys)
            for row in rows:
                record = dict(run=index, seed=args.seed, start=args.start, minutes=args.minutes, **row)
                if writer is None:
                    writer = csv.DictWriter(sys.stdout, fieldnames=list(record), lineterminator="\n")
                    writer.writeheader()
                writer.writerow(record)
                complete &= bool(row["complete"])
            sys.stdout.flush()
    return 0 if complete else 1


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["expc"]:
        from .expc import main as expc_main
        return expc_main(argv[1:])
    if argv[:1] == ["esp32"]:
        from .esp32 import main as esp32_main
        return esp32_main(argv[1:])
    if argv[:1] == ["detection-load"]:
        from .detection_load import main as load_main
        return load_main(argv[1:])
    if argv[:1] == ["loss"]:
        from .loss import main as loss_main
        return loss_main(argv[1:])
    if argv[:1] == ["scenario"]:
        return scenario_main(argv[1:])
    cli = argparse.ArgumentParser(description=__doc__)
    cli.epilog = "YAML 실험은 python -m network.experiments scenario --help 참조"
    cli.add_argument("--minutes", type=int, default=2)
    cli.add_argument("--repeat", type=int, default=1)
    cli.add_argument("--seed", type=int, default=2026)
    cli.add_argument("--start", default="2026-12-20T00:00:00Z")
    cli.add_argument("--timeout", type=int, default=60)
    args = cli.parse_args(argv)
    if min(args.minutes, args.repeat, args.timeout) < 1 or args.seed < 0:
        cli.error("분·반복 수·제한 시간은 양수, 시드는 0 이상이어야 합니다")
    try:
        dt = datetime.fromisoformat(args.start)
        if dt.tzinfo is None or dt.second or dt.microsecond:
            raise ValueError("시간대가 있는 분 경계 시각을 지정하세요")
        args.start = dt.astimezone(UTC).isoformat()
    except (ValueError, OverflowError) as exc:
        cli.error(str(exc))
    args.mosquitto = shutil.which(os.getenv("MOSQUITTO_BIN", "mosquitto"))
    if not args.mosquitto or not (ROOT / "emulator/__main__.py").is_file():
        cli.error("로컬 Mosquitto 실행 파일과 #14 에뮬레이터가 필요합니다")
    try:
        return asyncio.run(run(args))
    except TimeoutError:
        cli.error("실험 제한 시간을 초과했습니다")
    except (RuntimeError, OSError) as exc:
        cli.error(str(exc))


def scenario_main(argv):
    from .pipeline import execute
    from .scenario import Scenario

    cli = argparse.ArgumentParser(description="로컬 탐지 평가와 CSV 출력")
    cli.add_argument("yaml", type=Path)
    cli.add_argument("--output", type=Path, required=True)
    cli.add_argument("--models", type=Path, help="직접 학습한 fr01.joblib 등의 경로")
    args = cli.parse_args(argv)
    binary = shutil.which(os.getenv("MOSQUITTO_BIN", "mosquitto"))
    try:
        config = Scenario.load(args.yaml)
        return asyncio.run(execute(config, args.output, args.models, binary))
    except TimeoutError:
        cli.error("시나리오 실행 제한 시간을 초과했습니다")
    except (ValueError, OSError, RuntimeError, ImportError, OverflowError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    sys.exit(main())
