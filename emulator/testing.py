"""테스트용 로컬 Mosquitto 실행 도우미 (emulator·detection 통합 테스트가 함께 쓴다).

브로커가 바로 죽거나 포트가 열리지 않으면, 브로커가 남긴 로그를 담아 BrokerError를 낸다.
예전 테스트는 브로커 출력을 버려서 CI의 ConnectionRefused 원인을 알 수 없었다 (#10).
"""
from __future__ import annotations

import contextlib
import os
import shutil
import socket
import subprocess
import time
from pathlib import Path


class BrokerError(RuntimeError):
    pass


def mosquitto_bin() -> str | None:
    """환경변수 MOSQUITTO_BIN, 없으면 PATH의 mosquitto."""
    return os.environ.get("MOSQUITTO_BIN") or shutil.which("mosquitto")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _tail(path: Path, n: int = 40) -> str:
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as e:
        return f"(로그를 읽지 못함: {e})"
    return "\n".join(lines[-n:]) or "(브로커 로그 없음)"


@contextlib.contextmanager
def mosquitto(tmp_path, extra_conf: str = "", timeout_s: float = 10.0, exe: str | None = None):
    """127.0.0.1의 빈 포트에 익명 허용 브로커를 띄우고 포트 번호를 넘긴다."""
    exe = exe or mosquitto_bin()
    if not exe:
        raise BrokerError("mosquitto 실행 파일 없음 (MOSQUITTO_BIN 설정)")
    tmp_path = Path(tmp_path)
    port = free_port()
    conf = tmp_path / "mosquitto.conf"
    log = tmp_path / "mosquitto.log"
    conf.write_text(f"listener {port} 127.0.0.1\nallow_anonymous true\nmax_queued_messages 100000\n"
                    f"log_dest stderr\n{extra_conf}", encoding="utf-8")
    with open(log, "wb") as lf:
        proc = subprocess.Popen([exe, "-c", str(conf)], stdout=lf, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + timeout_s
            while True:
                if proc.poll() is not None:
                    raise BrokerError(f"mosquitto가 시작 직후 종료됨 (종료 코드 {proc.returncode}, {exe})\n"
                                      f"--- 브로커 로그 ---\n{_tail(log)}")
                try:
                    socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
                    break
                except OSError:
                    if time.monotonic() > deadline:
                        raise BrokerError(f"mosquitto 포트 {port}가 {timeout_s}초 안에 열리지 않음 ({exe})\n"
                                          f"--- 브로커 로그 ---\n{_tail(log)}") from None
                    time.sleep(0.05)
            yield port
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
