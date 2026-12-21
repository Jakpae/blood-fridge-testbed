"""대시보드 구독 필터와 실제 수신 권한을 별도로 검증한다."""
import os
from contextlib import contextmanager
from queue import Empty, Queue

import paho.mqtt.client as mqtt
import pytest

from broker.policy import policy
from collector.settings import FRIDGES, HOST, MQTT_CA, SITE
from collector.topology import client_id

FILTERS = {"bft/v1/+/+/+/status", "bft/v1/+/+/det/alarm"}
PATHS = ("pwr/status", "env/status", "det/status", "det/alarm")


def test_dashboard_policy(monkeypatch):
    monkeypatch.setenv("SITE", "lab01")
    monkeypatch.setenv("FRIDGES", "fr01,fr02")
    for name in ("COLLECTOR", "EVAL", "DASHBOARD",
                 *(f"{f}_{n}" for f in ("FR01", "FR02") for n in ("ENV", "PWR", "DET", "GT"))):
        monkeypatch.setenv("MQTT_" + name, "test-only")
    config = policy()
    ids = {c["username"]: c["clientid"] for c in config["clients"]}
    assert len(set(ids.values())) == len(config["clients"]) == 11
    assert ids["collector"] == "gateway" and ids["dashboard"] == "bft-dashboard-bridge"
    assert ids["eval"] == "eval"
    for fridge in ("fr01", "fr02"):
        assert ids[f"{fridge}-det"] == f"det-lab01-{fridge}"
        assert ids[f"{fridge}-gt"] == f"emu-lab01-{fridge}-gt"
        for node in ("pwr", "env"):
            assert ids[f"{fridge}-{node}"] == f"lab01-{fridge}-{node}"
    role = next(r for r in config["roles"] if r["rolename"] == "dashboard")
    reads = {f"bft/v1/lab01/{f}/{p}" for f in ("fr01", "fr02") for p in PATHS}
    expected = {("subscribeLiteral", t) for t in reads | FILTERS}
    expected.update(("publishClientReceive", t) for t in reads)
    assert {(a["acltype"], a["topic"]) for a in role["acls"] if a["allow"]} == expected
    assert not config["defaultACLAccess"]["publishClientSend"]
    assert not config["defaultACLAccess"]["publishClientReceive"]
    monkeypatch.setenv("MQTT_DASHBOARD", "")
    with pytest.raises(ValueError, match="dashboard"):
        policy()


@contextmanager
def connection(name, port):
    replies, messages = Queue(), Queue()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id(SITE, name), protocol=mqtt.MQTTv5)
    client.username_pw_set(name, os.environ["MQTT_" + name.upper().replace("-", "_")])
    if port == 8883:
        client.tls_set(MQTT_CA or "certs/generated/ca.crt")
    client.on_subscribe = lambda c, u, mid, codes, p: replies.put([r.value for r in codes])
    client.on_publish = lambda c, u, mid, code, p: replies.put(code.value)
    client.on_message = lambda c, u, m: None if m.retain else messages.put(m.topic)
    client.connect(os.getenv("BIND_IP", HOST) if port == 8883 else HOST, port)
    client.loop_start()
    try:
        yield client, replies, messages
    finally:
        client.disconnect()
        client.loop_stop()


@pytest.mark.skipif(os.getenv("LIVE") != "1", reason="격리된 게이트웨이 필요")
@pytest.mark.parametrize("port", [8883] if MQTT_CA else [1883, 8883])
def test_dashboard_broker(port):
    fridge = FRIDGES[0]
    root = f"bft/v1/{SITE}/{fridge}/"
    with connection("dashboard", port) as (client, replies, messages):
        client.subscribe([(t, 1) for t in sorted(FILTERS)])
        assert replies.get(timeout=5) == [1, 1]
        blocked = ("gt/status", "gt/tele", "gt/#", "pwr/tele", "env/tele", "+/tele", "det/est", "det/#", "#")
        client.subscribe([(root + t, 1) for t in blocked])
        assert replies.get(timeout=5) == [135] * len(blocked)
        for path in (*PATHS, "gt/tele", "env/tele"):
            client.publish(root + path, b"{}", qos=1)
            assert replies.get(timeout=5) == 135
        # 광역 필터가 있어도 gt 상태는 전달되지 않아야 한다.
        for node in ("gt", "pwr"):
            with connection(f"{fridge}-{node}", port) as (pub, ack, _):
                pub.publish(root + node + "/status", b'{"online":true}', qos=1)
                assert ack.get(timeout=5) in (0, 16)
        assert messages.get(timeout=5) == root + "pwr/status"
        with pytest.raises(Empty):
            messages.get(timeout=.3)
        for f in FRIDGES:
            client.subscribe([(f"bft/v1/{SITE}/{f}/{path}", 1) for path in PATHS])
            assert replies.get(timeout=5) == [1] * len(PATHS)
