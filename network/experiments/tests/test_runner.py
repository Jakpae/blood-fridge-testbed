"""실험 완전성, 반복 실행 및 실패 시 정리를 확인한다."""
import asyncio
import csv
import os
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from network.experiments import __main__ as runner

LIVE = pytest.mark.skipif(os.getenv("BFT_NETWORK_LIVE") != "1", reason="로컬 통합 시험")
HEADER = "topic,samples,duplicates,invalid,seq_missing\n"
PWR = "bft/v1/lab01/fr01/pwr/tele"
ENV = "bft/v1/lab01/fr01/env/tele"


@pytest.mark.parametrize("value", ["11,0,0,0", "12,1,0,0", "12,0,1,0", "12,0,0,1"])
def test_incomplete(value):
    data = f"{HEADER}{PWR},12,0,0,0\n{ENV},{value}\n"
    rows = runner.parse_result(data.encode(), 12)
    assert [r["complete"] for r in rows] == [1, 0]


def test_missing_topic():
    with pytest.raises(RuntimeError):
        runner.parse_result(f"{HEADER}{ENV},12,0,0,0\n".encode(), 12)


@pytest.mark.parametrize("args", [
    ["--minutes", "0"], ["--repeat", "-1"], ["--seed", "-1"], ["--timeout", "0"],
    ["--start", "2026-01-01T00:00:30Z"], ["--start", "2026-01-01T00:00"],
    ["--host", "203.0.113.1"],
])
def test_reject_before_start(args, monkeypatch):
    monkeypatch.setattr(asyncio, "run", lambda _: pytest.fail("실행 전에 거부해야 함"))
    with pytest.raises(SystemExit) as error:
        runner.main(args)
    assert error.value.code == 2


def test_timeout_reaps_child():
    async def check():
        with pytest.raises(TimeoutError):
            async with asyncio.timeout(5) as guard:
                async with runner.child(sys.executable, "-c", "import time; time.sleep(60)") as proc:
                    guard.reschedule(asyncio.get_running_loop().time())
                    await proc.wait()
        assert proc.returncode is not None

    asyncio.run(check())


@LIVE
def test_repeat_baseline(tmp_path):
    env = dict(os.environ, TMPDIR=str(tmp_path), TEMP=str(tmp_path), TMP=str(tmp_path))
    result = subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "network.experiments", "--repeat", "2",
         "--minutes", "2", "--seed", "251", "--start", "2026-12-20T09:00+09:00"],
        cwd=runner.ROOT, capture_output=True, check=False, env=env, text=True,
        encoding="utf-8", timeout=90)
    assert result.returncode == 0, result.stderr
    rows = list(csv.DictReader(result.stdout.splitlines()))
    assert [(r["run"], r["topic"]) for r in rows] == [
        ("1", PWR), ("1", ENV), ("2", PWR), ("2", ENV)]
    for r in rows:
        assert r["seed"] == "251" and r["start"] == "2026-12-20T00:00:00+00:00"
        assert r["expected"] == r["samples"] == "12"
        assert r["complete"] == "1" and r["age_mean_ms"] == ""
        assert float(r["envelope_bytes_mean"]) > 64
    assert not list(tmp_path.glob("bft-baseline-*"))


@LIVE
def test_failure_cleanup(monkeypatch):
    state = {}
    original = runner.emulator

    async def fail_on_run(*args):
        if args[0] == "keygen":
            return await original(*args)
        state["port"] = int(args[args.index("--port") + 1])
        state["key"] = Path(args[args.index("--keys-file") + 1])
        assert state["key"].is_file()
        raise RuntimeError("실험 중단 시험")

    monkeypatch.setattr(runner, "emulator", fail_on_run)
    with pytest.raises(SystemExit) as error:
        runner.main([])
    assert error.value.code == 2
    assert not state["key"].parent.exists()
    with socket.socket() as probe:
        probe.settimeout(1)
        assert probe.connect_ex((runner.HOST, state["port"])) != 0
