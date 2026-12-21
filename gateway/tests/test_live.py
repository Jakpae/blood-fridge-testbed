import os
import socket
import struct
import subprocess
import time
from queue import Queue
from urllib.request import Request, urlopen

import paho.mqtt.client as mqtt
import pytest
from dotenv import dotenv_values

from collector.settings import DB, FRIDGES, HOST, MQTT_CA, SITE
from collector.topology import client_id

pytestmark = pytest.mark.skipif(os.getenv("LIVE") != "1", reason="실행 중인 게이트웨이 필요")


@pytest.mark.parametrize("port", [8883] if MQTT_CA else [1883, 8883])
@pytest.mark.parametrize("fridge", FRIDGES)
def test_acl(port, fridge):
    replies = Queue()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id(SITE, f"{fridge}-det"), protocol=mqtt.MQTTv5)
    client.username_pw_set(f"{fridge}-det", os.environ[f"MQTT_{fridge.upper()}_DET"])
    if port == 8883:
        client.tls_set(MQTT_CA or "certs/generated/ca.crt")
    client.on_subscribe = lambda c, u, mid, codes, p: replies.put([r.value for r in codes])
    client.on_publish = lambda c, u, mid, code, p: replies.put(code.value)
    client.connect(os.getenv("BIND_IP", HOST) if port == 8883 else HOST, port)
    client.loop_start()
    try:
        base = f"bft/v1/{SITE}/{fridge}/"
        client.subscribe([(base + t, 1) for t in ("env/tele", "gt/#", "gt/tele", "+/tele")])
        assert replies.get(timeout=5) == [1, 135, 135, 135]
        for other in set(FRIDGES) - {fridge}:
            client.subscribe(f"bft/v1/{SITE}/{other}/env/tele", 1)
            assert replies.get(timeout=5) == [135]
            client.publish(f"bft/v1/{SITE}/{other}/det/est", b"{}", qos=1)
            assert replies.get(timeout=5) == 135
        client.publish(base + "env/tele", b"{}", qos=1)
        assert replies.get(timeout=5) == 135
    finally:
        client.disconnect()
        client.loop_stop()


@pytest.mark.parametrize("fridge", FRIDGES)
def test_storage(fridge):
    from tools.publish import publish_next

    sample = publish_next(fridge)
    wait_point(sample, "tele", "v_T")


def has_point(sample, bucket, field):
    node = sample["id"]
    query = f'''from(bucket:"{bucket}")
        |> range(start: time(v: {sample["ts"] * 1000000}), stop: time(v: {(sample["ts"] + 1) * 1000000}))
        |> filter(fn: (r) => r.id == "{node}" and r._field == "{field}")
        |> filter(fn: (r) => r._value == 4.12)'''
    req = Request(DB + "/api/v2/query?org=bft", query.encode(),
                  {"Authorization": "Token " + dotenv_values("influx-secrets/read/.env")["INFLUX_READ_TOKEN"],
                   "Content-Type": "application/vnd.flux"})
    with urlopen(req, timeout=5) as response:
        return node in response.read().decode()


def wait_point(sample, bucket, field):
    for _ in range(100):
        if has_point(sample, bucket, field):
            return
        time.sleep(0.25)
    pytest.fail(f"{bucket}에 표본 없음 {sample}")


def test_gt_bucket():
    from tools.publish import next_boot, publish

    fridge = FRIDGES[0]
    sample = publish(fridge, next_boot(fridge), 0, "gt")
    wait_point(sample, "gt", "v_T_true")
    assert not has_point(sample, "tele", "v_T_true")


@pytest.mark.skipif(os.getenv("LIVE_OUTAGE") != "1", reason="테스트 전용 Compose에서만 DB 중지")
def test_outage():
    from tools.publish import next_boot, publish

    fridge = FRIDGES[0]
    boot = next_boot(fridge)
    samples = []
    try:
        subprocess.run(["docker", "compose", "stop", "influx"], check=True)
        for seq in range(4):
            samples.append(publish(fridge, boot, seq))
            time.sleep(0.25)
        # 첫 표본의 신선도 허용 시간을 넘긴 뒤 복구한다.
        time.sleep(31)
    finally:
        subprocess.run(["docker", "compose", "up", "-d", "--wait", "influx"], check=True)
    for sample in samples:
        wait_point(sample, "tele", "v_T")


@pytest.mark.skipif(not MQTT_CA, reason="TLS 전용 구성에서만 확인")
def test_no_plaintext_listener():
    # 호스트 포트만 숨기고 내부 리스너가 남는 경우도 검사한다.
    subprocess.run(["docker", "compose", "exec", "-T", "collector", "python", "-c",
                    "import socket; s = socket.create_connection(('broker', 8883), 3); s.close(); "
                    "s = socket.socket(); s.settimeout(3); assert s.connect_ex(('broker', 1883)) != 0"],
                   check=True)
    with pytest.raises(OSError):
        socket.create_connection((HOST, 1883), timeout=3)


def test_chrony():
    # NTPv4 클라이언트 요청의 송신 시각이 응답에 그대로 포함되어야 한다.
    request = bytearray(48)
    request[0] = 0x23
    sent = time.time()
    struct.pack_into("!Q", request, 40, int((sent + 2208988800) * 2**32))
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
        client.settimeout(5)
        client.connect((os.getenv("BIND_IP") or "127.0.0.1", int(os.getenv("NTP_PORT") or "123")))
        client.send(request)
        reply = client.recv(512)
    assert len(reply) >= 48
    assert reply[0] & 7 == 4 and reply[0] >> 6 != 3
    assert reply[1] == 10
    assert reply[24:32] == request[40:48]
    timestamp = struct.unpack_from("!Q", reply, 40)[0] / 2**32 - 2208988800
    assert sent - 5 <= timestamp <= time.time() + 5
