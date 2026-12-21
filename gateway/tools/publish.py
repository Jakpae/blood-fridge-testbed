"""테스트 전용 env 노드로 10초 간격 표본 세 개를 보낸다."""
import argparse
import hmac
import json
import os
import time
from pathlib import Path

import paho.mqtt.publish as mqtt

from collector.settings import FRIDGES, HOST, MQTT_CA, MQTT_PORT, SITE, key
from collector.topology import client_id


def publish(fridge, boot, seq, role="env"):
    node = f"{SITE}/{fridge}/{role}"
    body = dict(id=node, boot=boot, seq=seq, ts=time.time_ns() // 1000000, v=({"T_true": 4.12, "door": 0, "attack": None}
                                              if role == "gt" else {"T": 4.12, "Te": -8.4}))
    raw = json.dumps(body, separators=(",", ":"))
    tag = hmac.digest(key(node), raw.encode(), "sha256").hex()
    mqtt.single(f"bft/v1/{node}/tele", json.dumps(dict(body=raw, tag=tag)), qos=1,
                client_id=client_id(SITE, f"{fridge}-{role}"),
                hostname=HOST, port=MQTT_PORT, tls={"ca_certs": MQTT_CA} if MQTT_CA else None,
                auth=dict(username=f"{fridge}-{role}",
                          password=os.environ[f"MQTT_{fridge.upper()}_{role.upper()}"]))
    return body


def next_boot(fridge):
    path = Path("state")
    path.mkdir(exist_ok=True)
    counter = path / f"test_boot_{fridge}"
    boot = int(counter.read_text()) + 1 if counter.exists() else 1
    counter.write_text(str(boot))
    return boot


def publish_next(fridge):
    return publish(fridge, next_boot(fridge), 0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fridge", choices=FRIDGES, default=FRIDGES[0])
    fridge = parser.parse_args().fridge
    boot = next_boot(fridge)
    for seq in range(3):
        if seq:
            time.sleep(10)
        print(publish(fridge, boot, seq))
