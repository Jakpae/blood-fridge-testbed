"""Mosquitto Dynamic Security 초기 설정을 만든다."""
import base64
import hashlib
import json
import os
import secrets
import sys

from collector.topology import client_id, collector_topics, topology


def policy():
    site, fridges = topology()
    clients, roles = [], []

    def account(name, writes=(), reads=(), filters=()):
        # Dynamic Security 설정 형식은 12바이트 salt를 사용한다.
        salt = secrets.token_bytes(12)
        password = os.environ["MQTT_" + name.upper().replace("-", "_")]
        identity = client_id(site, name)
        if not password or not identity:
            raise ValueError(name)
        digest = hashlib.pbkdf2_hmac("sha512", password.encode(), salt, 100000)
        clients.append(dict(username=name, clientid=identity, roles=[dict(rolename=name)],
                            salt=base64.b64encode(salt).decode(),
                            password=base64.b64encode(digest).decode(), iterations=100000))
        acls = []
        for action, topics in [("publishClientSend", writes), ("subscribeLiteral", [*reads, *filters]),
                               ("publishClientReceive", reads)]:
            for topic in topics:
                acls.append(dict(acltype=action, topic=topic, allow=True))
        roles.append(dict(rolename=name, acls=acls))

    evaluation = []
    dashboard = []
    for fridge in fridges:
        root = f"bft/v1/{site}/{fridge}"
        for node in ("pwr", "env", "gt"):
            account(f"{fridge}-{node}", [f"{root}/{node}/tele", f"{root}/{node}/status"])
        inputs = [f"{root}/{n}/{t}" for n in ("pwr", "env") for t in ("tele", "status")]
        results = [f"{root}/det/est", f"{root}/det/alarm"]
        account(f"{fridge}-det", [*results, f"{root}/det/status"], inputs)
        evaluation.extend([f"{root}/gt/tele", *results])
        dashboard.extend(f"{root}/{node}/status" for node in ("pwr", "env", "det"))
        dashboard.append(f"{root}/det/alarm")
    account("collector", reads=collector_topics(site, fridges))
    account("eval", reads=evaluation)
    # 구독 필터만 별도로 허용한다. 수신은 개별 토픽으로 제한해 gt/status도 제외한다.
    account("dashboard", reads=dashboard,
            filters=["bft/v1/+/+/+/status", "bft/v1/+/+/det/alarm"])
    return dict(clients=clients, roles=roles, defaultACLAccess=dict(
        publishClientSend=False, publishClientReceive=False, subscribe=False, unsubscribe=True))


if __name__ == "__main__":
    with open(sys.argv[1], "w") as out:
        json.dump(policy(), out)
