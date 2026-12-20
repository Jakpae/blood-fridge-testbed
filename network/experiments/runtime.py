import asyncio
import socket
import sys
from contextlib import asynccontextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PYTHON = (sys.executable, "-X", "utf8", "-m")
HOST = "127.0.0.1"


@asynccontextmanager
async def child(*cmd, **kwargs):
    proc = await asyncio.create_subprocess_exec(*cmd, cwd=ROOT, **kwargs)
    try:
        yield proc
    finally:
        if proc.returncode is None:
            try:
                proc.terminate()
                await asyncio.wait_for(proc.wait(), 3)
            except TimeoutError:
                proc.kill()
            except ProcessLookupError:
                pass
        await proc.wait()


async def emulator(*args):
    async with child(*PYTHON, "emulator", *args, stdout=asyncio.subprocess.DEVNULL) as proc:
        if await proc.wait():
            raise RuntimeError("에뮬레이터 실행 실패")


@asynccontextmanager
async def broker(binary, folder):
    with socket.socket() as sock:
        sock.bind((HOST, 0))
        port = sock.getsockname()[1]
    config = folder / "mosquitto.conf"
    config.write_text(f"listener {port} {HOST}\nallow_anonymous true\nmax_queued_messages 100000\n", encoding="ascii")
    async with child(binary, "-c", str(config), stdout=sys.stderr) as server:
        while True:
            if server.returncode is not None:
                raise RuntimeError("테스트 브로커 시작 실패")
            try:
                _, writer = await asyncio.open_connection(HOST, port)
            except OSError:
                await asyncio.sleep(.05)
                continue
            writer.close()
            await writer.wait_closed()
            break
        yield str(port)
        if server.returncode is not None:
            raise RuntimeError("실험 도중 브로커가 종료됐습니다")
