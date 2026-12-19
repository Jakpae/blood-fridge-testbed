import os
import socket
import struct
import time
from queue import Queue
from urllib.request import Request, urlopen

import paho.mqtt.client as mqtt
import pytest

from collector.settings import DB, FRIDGES, HOST, SITE

pytestmark = pytest.mark.skipif(os.getenv("LIVE") != "1", reason="실행 중인 게이트웨이 필요")


@pytest.mark.parametrize("port", [1883, 8883])
@pytest.mark.parametrize("fridge", FRIDGES)
def test_acl(port, fridge):
    replies = Queue()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, protocol=mqtt.MQTTv5)
    client.username_pw_set(f"{fridge}-det", os.environ[f"MQTT_{fridge.upper()}_DET"])
    if port == 8883:
        client.tls_set("certs/generated/ca.crt")
    client.on_subscribe = lambda c, u, mid, codes, p: replies.put([r.value for r in codes])
    client.on_publish = lambda c, u, mid, code, p: replies.put(code.value)
    client.connect(HOST, port)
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
    node = sample["id"]
    query = f'''from(bucket:"tele")
        |> range(start: time(v: {sample["ts"] * 1000000}), stop: time(v: {(sample["ts"] + 1) * 1000000}))
        |> filter(fn: (r) => r.id == "{node}" and r._field == "v_T")
        |> filter(fn: (r) => r._value == 4.12)'''
    req = Request(DB + "/api/v2/query?org=bft", query.encode(),
                  {"Authorization": "Token " + os.environ["INFLUX_TOKEN"],
                   "Content-Type": "application/vnd.flux"})
    for _ in range(20):
        time.sleep(0.25)
        with urlopen(req, timeout=5) as response:
            if node in response.read().decode():
                return
    pytest.fail("새 표본이 InfluxDB에 없음")


def test_chrony():
    # NTPv4 클라이언트 요청의 송신 시각이 응답에 그대로 포함되어야 한다.
    request = bytearray(48)
    request[0] = 0x23
    sent = time.time()
    struct.pack_into("!Q", request, 40, int((sent + 2208988800) * 2**32))
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
        client.settimeout(5)
        client.connect((os.getenv("BIND_IP", "127.0.0.1"), 123))
        client.send(request)
        reply = client.recv(512)
    assert len(reply) >= 48
    assert reply[0] & 7 == 4 and reply[0] >> 6 != 3
    assert reply[1] == 10
    assert reply[24:32] == request[40:48]
    timestamp = struct.unpack_from("!Q", reply, 40)[0] / 2**32 - 2208988800
    assert sent - 5 <= timestamp <= time.time() + 5
