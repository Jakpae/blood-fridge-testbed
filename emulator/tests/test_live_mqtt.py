"""실제 Mosquitto 브로커를 거쳐 발행·수신되는지 확인한다.

Mosquitto 실행 파일을 찾지 못하면 건너뛴다. 찾는 순서:
  1) 환경변수 MOSQUITTO_BIN (mosquitto 실행 파일 경로)
  2) PATH의 mosquitto
(순수 Python 브로커 amqtt는 대량 QoS 1 전달에서 메시지가 빠져서 쓰지 않는다.)
"""
import json
import os
import shutil
import socket
import subprocess
import threading
import time

import paho.mqtt.client as mqtt
import pytest

from emulator.keys import KeyStore, keygen_lines
from emulator.publishers import MqttPublisher
from emulator.runner import VirtualFridge, run
from emulator.scenario import build_scenario
from emulator.state import BootCounter

from spec_verifier import SpecVerifier

MOSQUITTO = os.environ.get("MOSQUITTO_BIN") or shutil.which("mosquitto")
pytestmark = pytest.mark.skipif(not MOSQUITTO, reason="mosquitto 실행 파일 없음 (MOSQUITTO_BIN 설정)")


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def broker(tmp_path):
    port = free_port()
    conf = tmp_path / "mosquitto.conf"
    conf.write_text(f"listener {port} 127.0.0.1\nallow_anonymous true\nmax_queued_messages 100000\n")
    proc = subprocess.Popen([MOSQUITTO, "-c", str(conf)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.1).close()
            break
        except OSError:
            time.sleep(0.05)
    yield port
    proc.terminate()
    proc.wait(5)


def test_publish_through_broker(broker, tmp_path):
    ids = [f"lab01/fr01/{n}" for n in ("pwr", "env", "gt")]
    kf = tmp_path / "k.env"
    kf.write_text("\n".join(keygen_lines(ids)), encoding="utf-8")
    keys = KeyStore(kf)

    got = []
    sub = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2, client_id="test-sub")
    ready = threading.Event()
    sub.on_connect = lambda c, u, f, r, p: (c.subscribe("bft/v1/#", qos=1), ready.set())
    sub.on_message = lambda c, u, m: got.append((m.topic, m.payload))
    sub.connect("127.0.0.1", broker)
    sub.loop_start()
    assert ready.wait(5)
    time.sleep(0.3)

    df = build_scenario(5, seed=3)
    f = VirtualFridge("lab01", "fr01", df, keys, BootCounter(tmp_path))
    pub = MqttPublisher([f], "127.0.0.1", broker)
    run([f], pub, 1_797_724_800_000, speed=0, log=None)

    expected = 3 * 5 * 6
    for _ in range(200):
        if sum(t.endswith("/tele") for t, _ in got) >= expected:
            break
        time.sleep(0.05)
    sub.loop_stop()
    sub.disconnect()

    tele = [(t, p) for t, p in got if t.endswith("/tele")]
    assert len(tele) == expected
    v = SpecVerifier({i: keys.get(i) for i in ids})
    for t, p in tele:
        assert v.check(t, p, None) == "ok"
    st = [json.loads(p) for t, p in got if t.endswith("/status")]
    assert any(s.get("online") for s in st) and {"online": False} in st
