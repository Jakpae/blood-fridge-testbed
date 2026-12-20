"""실제 로컬 Mosquitto와 에뮬레이터가 있을 때만 통합 시험한다."""
import csv
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.skipif(os.getenv("BFT_NETWORK_LIVE") != "1", reason="통합 환경에서만 실행")
def test_local_emulator(tmp_path):
    broker = os.getenv("MOSQUITTO_BIN") or shutil.which("mosquitto")
    assert broker and (ROOT / "emulator/__main__.py").exists()
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    py = [sys.executable, "-X", "utf8", "-m"]
    keys = tmp_path / ".env"
    subprocess.run([*py, "emulator", "keygen", "--out", str(keys)], cwd=ROOT, check=True, timeout=30)
    processes = []
    try:
        # Mosquitto 2.x는 설정 파일 없이 시작하면 로컬에서만 연결을 받는다.
        server = subprocess.Popen([broker, "-p", str(port)])
        processes.append(server)
        for _ in range(100):
            if server.poll() is not None:
                pytest.fail("브로커 기동 실패")
            try:
                socket.create_connection(("127.0.0.1", port), timeout=.1).close()
                break
            except OSError:
                time.sleep(.05)
        else:
            pytest.fail("브로커 기동 시간 초과")
        observer = subprocess.Popen(
            [*py, "network", "observe", "--clock", "message", "--port", str(port),
             "--seconds", "30", "--limit", "24"], cwd=ROOT, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, encoding="utf-8")
        processes.append(observer)
        assert observer.stderr.readline().strip() == "구독 준비 완료"
        subprocess.run([*py, "emulator", "--broker", "127.0.0.1", "--port", str(port),
                        "--keys-file", str(keys), "--state-dir", str(tmp_path / "state"),
                        "--duration-min", "2", "--speed", "0", "--no-gt"],
                       cwd=ROOT, check=True, timeout=30)
        out, err = observer.communicate(timeout=35)
        assert observer.returncode == 0, err
        rows = list(csv.DictReader(out.splitlines()))
        assert len(rows) == 2
        for row in rows:
            assert row["samples"] == "12"
            assert row["seq_missing"] == row["invalid"] == row["duplicates"] == "0"
            assert float(row["connect_ms"]) > 0 and float(row["envelope_bytes_mean"]) > 64
            assert row["age_mean_ms"] == ""
    finally:
        for process in reversed(processes):
            if process.poll() is None:
                process.terminate()
            process.wait(timeout=5)
