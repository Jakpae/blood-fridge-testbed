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


def test_status_restored_after_reconnect(broker, tmp_path):
    """연결이 끊겨 브로커가 LWT(offline)를 retain해도 재접속 후 online으로 돌아와야 한다 (#14 리뷰)."""
    from emulator.runner import Outgoing

    ids = [f"lab01/fr01/{n}" for n in ("pwr", "env", "gt")]
    kf = tmp_path / "k.env"
    kf.write_text("\n".join(keygen_lines(ids)), encoding="utf-8")
    fr = VirtualFridge("lab01", "fr01", build_scenario(5, seed=1), KeyStore(kf), BootCounter(tmp_path))
    pub = MqttPublisher([fr], "127.0.0.1", broker, keepalive=5)
    pub.publish(Outgoing(fr.status_topic("pwr"), fr.status_payload(True, 1), retain=True))
    pub._drain(0)

    seen = []
    sub = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2)
    sub.on_message = lambda c, u, m: seen.append(json.loads(m.payload)["online"])
    sub.connect("127.0.0.1", broker)
    sub.subscribe("bft/v1/lab01/fr01/pwr/status", qos=1)
    sub.loop_start()
    time.sleep(0.5)
    # 예고 없이 소켓을 끊는다 → 브로커는 LWT를 발행, paho는 자동 재접속
    pub.clients["lab01/fr01/pwr"].socket().shutdown(socket.SHUT_RDWR)
    deadline = time.time() + 15
    while pub.reconnects == 0 and time.time() < deadline:
        time.sleep(0.1)
    time.sleep(1.0)
    sub.loop_stop()
    pub._close()
    assert pub.reconnects >= 1
    assert seen[0] is True and False in seen      # 처음 online, 끊겨서 LWT offline
    assert seen[-1] is True                        # 재접속 후 online 복구

    # 재접속 후 받은 retained 값도 online이어야 한다
    last = []
    chk = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2)
    chk.on_message = lambda c, u, m: last.append(json.loads(m.payload)["online"])
    chk.connect("127.0.0.1", broker)
    chk.subscribe("bft/v1/lab01/fr01/pwr/status", qos=1)
    chk.loop_start()
    time.sleep(0.5)
    chk.loop_stop()
    assert last == [True]
