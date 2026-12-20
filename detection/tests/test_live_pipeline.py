"""종단 간: 에뮬레이터(프로세스) → Mosquitto → 탐지기(프로세스) → det/alarm 구독.

Mosquitto가 없으면 건너뛴다 (환경변수 MOSQUITTO_BIN 또는 PATH의 mosquitto).
"""
import contextlib
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import paho.mqtt.client as mqtt
import pytest

from emulator.keys import keygen_lines
from emulator.testing import mosquitto, mosquitto_bin

ROOT = Path(__file__).resolve().parents[2]
MOSQUITTO = mosquitto_bin()
pytestmark = pytest.mark.skipif(not MOSQUITTO, reason="mosquitto 실행 파일 없음 (MOSQUITTO_BIN 설정)")
IDS = [f"lab01/fr01/{n}" for n in ("pwr", "env", "gt", "det")]
MINUTES, ATTACK_AT = 330, 250


def test_end_to_end(art_path, tmp_path):
    stack = contextlib.ExitStack()
    procs = []
    try:
        port = stack.enter_context(mosquitto(tmp_path))   # 실패하면 브로커 로그를 담아 알려 준다 (emulator/testing.py)
        kf = tmp_path / "keys.env"
        kf.write_text("\n".join(keygen_lines(IDS)), encoding="utf-8")

        got, ready = [], threading.Event()
        sub = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2, client_id="test-eval")
        sub.on_connect = lambda c, u, f, r, p: (c.subscribe("bft/v1/lab01/fr01/det/#", qos=1), ready.set())
        sub.on_message = lambda c, u, m: got.append((m.topic, m.payload))
        sub.connect("127.0.0.1", port)
        sub.loop_start()
        assert ready.wait(5)

        py = sys.executable
        env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
        det = subprocess.Popen([py, "-m", "detection", "run", "--artifact", str(art_path), "--broker", "127.0.0.1",
                                "--port", str(port), "--keys-file", str(kf), "--clock", "message",
                                "--state-dir", str(tmp_path / "det"), "--max-minutes", str(MINUTES), "--idle-close-s", "2"],
                               cwd=ROOT, env=env, stderr=subprocess.PIPE, text=True, encoding="utf-8")
        procs.append(det)
        for _ in range(200):     # 탐지기가 구독을 시작할 때까지 기다린다 (retain된 status로 확인)
            if any(t.endswith("/det/status") and json.loads(p).get("online") for t, p in got):
                break
            time.sleep(0.05)
        emu = subprocess.run([py, "-m", "emulator", "--broker", "127.0.0.1", "--port", str(port), "--keys-file", str(kf),
                              "--state-dir", str(tmp_path / "emu"), "--speed", "0", "--duration-min", str(MINUTES),
                              "--start", "2026-12-20T09:00", "--attack", "offset", "--at", str(ATTACK_AT)],
                             cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", timeout=120)
        assert emu.returncode == 0, emu.stderr
        _, err = det.communicate(timeout=180)
        assert det.returncode == 0, err
        time.sleep(1.0)          # 마지막 det/est가 구독자에게 도착할 때까지
        sub.loop_stop()
        sub.disconnect()
    finally:
        for p in procs:
            if p.poll() is None:
                p.terminate()
        stack.close()

    est = [t for t, _ in got if t.endswith("/det/est")]
    alarms = [json.loads(json.loads(p)["body"])["v"] for t, p in got if t.endswith("/det/alarm")]
    assert len(est) == MINUTES, err          # 마지막 분까지 모두 닫혀야 한다 (#17 리뷰)
    assert "구간 마감 뒤 도착해 버린 표본 0" in err, err       # 노드별 도착 순서가 달라도 정상 표본을 버리지 않는다
    assert any(a["event"] == "start" for a in alarms), err
    assert "'ok'" in err and "auth_fail" not in err
