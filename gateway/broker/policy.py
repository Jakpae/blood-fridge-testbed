"""Mosquitto Dynamic Security 초기 설정을 만든다."""
import base64
import hashlib
import json
import os
import secrets
import sys


def policy():
    root = f"bft/v1/{os.environ['SITE']}/{os.environ['FRIDGE']}"
    inputs = ["pwr/tele", "env/tele", "pwr/status", "env/status"]
    results = ["det/est", "det/alarm"]
    clients, roles = [], []

    def account(name, writes=(), reads=()):
        # Dynamic Security 설정 형식은 12바이트 salt를 사용한다.
        salt = secrets.token_bytes(12)
        password = os.environ["MQTT_" + name.upper()]
        if not password:
            raise ValueError(name)
        digest = hashlib.pbkdf2_hmac("sha512", password.encode(), salt, 100000)
        clients.append(dict(username=name, roles=[dict(rolename=name)],
                            salt=base64.b64encode(salt).decode(),
                            password=base64.b64encode(digest).decode(), iterations=100000))
        acls = []
        for action, topics in [("publishClientSend", writes), ("subscribeLiteral", reads),
                               ("publishClientReceive", reads)]:
            for topic in topics:
                acls.append(dict(acltype=action, topic=f"{root}/{topic}", allow=True))
        roles.append(dict(rolename=name, acls=acls))

    for node in ("pwr", "env", "gt"):
        account(node, [node + "/tele", node + "/status"])
    account("det", results + ["det/status"], inputs)
    account("collector", reads=inputs[:2] + results + ["gt/tele"])
    account("eval", reads=["gt/tele", *results])
    return dict(clients=clients, roles=roles, defaultACLAccess=dict(
        publishClientSend=False, publishClientReceive=False, subscribe=False, unsubscribe=True))


if __name__ == "__main__":
    with open(sys.argv[1], "w") as out:
        json.dump(policy(), out)
