"""테스트 전용 env 노드로 10초 간격 표본 세 개를 보낸다."""
import hmac
import json
import os
import time
from pathlib import Path

import paho.mqtt.publish as mqtt

from collector.settings import HOST, ROOT, key


def publish(boot, seq):
    node = ROOT + "/env"
    body = dict(id=node, boot=boot, seq=seq, ts=time.time_ns() // 1000000, v={"T": 4.12, "Te": -8.4})
    raw = json.dumps(body, separators=(",", ":"))
    tag = hmac.digest(key(node), raw.encode(), "sha256").hex()
    mqtt.single(f"bft/v1/{node}/tele", json.dumps(dict(body=raw, tag=tag)), qos=1,
                hostname=HOST, auth=dict(username="env", password=os.environ["MQTT_ENV"]))
    return body


def next_boot():
    path = Path("state")
    path.mkdir(exist_ok=True)
    counter = path / "test_boot"
    boot = int(counter.read_text()) + 1 if counter.exists() else 1
    counter.write_text(str(boot))
    return boot


def publish_next():
    return publish(next_boot(), 0)


if __name__ == "__main__":
    boot = next_boot()
    for seq in range(3):
        if seq:
            time.sleep(10)
        print(publish(boot, seq))
