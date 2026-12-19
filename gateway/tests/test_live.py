import os
import time
from queue import Queue
from urllib.request import Request, urlopen

import paho.mqtt.client as mqtt
import pytest

from collector.settings import DB, HOST, ROOT

pytestmark = pytest.mark.skipif(os.getenv("LIVE") != "1", reason="실행 중인 게이트웨이 필요")


@pytest.mark.parametrize("port", [1883, 8883])
def test_acl(port):
    replies = Queue()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, protocol=mqtt.MQTTv5)
    client.username_pw_set("det", os.environ["MQTT_DET"])
    if port == 8883:
        client.tls_set("certs/generated/ca.crt")
    client.on_subscribe = lambda c, u, mid, codes, p: replies.put([r.value for r in codes])
    client.on_publish = lambda c, u, mid, code, p: replies.put(code.value)
    client.connect(HOST, port)
    client.loop_start()
    try:
        base = f"bft/v1/{ROOT}/"
        client.subscribe([(base + t, 1) for t in ("env/tele", "gt/#", "gt/tele", "+/tele")])
        assert replies.get(timeout=5) == [1, 135, 135, 135]
        client.publish(base + "env/tele", b"{}", qos=1)
        assert replies.get(timeout=5) == 135
    finally:
        client.disconnect()
        client.loop_stop()


def test_storage():
    from tools.publish import publish_next

    sample = publish_next()
    query = f'''from(bucket:"tele")
        |> range(start: time(v: {sample["ts"] * 1000000}), stop: time(v: {(sample["ts"] + 1) * 1000000}))
        |> filter(fn: (r) => r.id == "{ROOT}/env" and r._field == "v_T")
        |> filter(fn: (r) => r._value == 4.12)'''
    req = Request(DB + "/api/v2/query?org=bft", query.encode(),
                  {"Authorization": "Token " + os.environ["INFLUX_TOKEN"],
                   "Content-Type": "application/vnd.flux"})
    for _ in range(20):
        time.sleep(0.25)
        with urlopen(req, timeout=5) as response:
            if ROOT + "/env" in response.read().decode():
                return
    pytest.fail("새 표본이 InfluxDB에 없음")
