import json
import os
import sqlite3
import time
from pathlib import Path
from urllib.request import Request, urlopen

import paho.mqtt.client as mqtt

from .integrity import verify
from .settings import DB, HOST, ROOT, key


def write(topic, body):
    # 복합 값은 JSON 문자열로 저장한다.
    fields = [f"boot={body['boot']}i", f"seq={body['seq']}i"]
    for name, value in body["v"].items():
        if value is None or not name.isascii() or not name.isidentifier():
            continue
        if isinstance(value, dict):
            value = json.dumps(value, ensure_ascii=False)
        if type(value) in (float, int):
            value = float(value)
        fields.append(f"v_{name}={json.dumps(value, ensure_ascii=False, allow_nan=False)}")
    kind = topic.rsplit("/", 1)[1]
    line = f"{kind},id={body['id']} {','.join(fields)} {body['ts']}"
    req = Request(DB + "/api/v2/write?org=bft&bucket=tele&precision=ms", line.encode(),
                  {"Authorization": "Token " + os.environ["INFLUX_TOKEN"],
                   "Content-Type": "text/plain"})
    with urlopen(req, timeout=10):
        pass


class Collector:
    def __init__(self, path, keys, clock="wall"):
        self.db = sqlite3.connect(path)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS verdict (received INTEGER, topic TEXT, code TEXT);
            CREATE TABLE IF NOT EXISTS counters (id TEXT PRIMARY KEY, boot INTEGER, seq INTEGER);
        """)
        self.last = {i: (b, s) for i, b, s in self.db.execute("SELECT * FROM counters")}
        self.keys = keys
        self.clock = clock

    def receive(self, topic, payload):
        now = time.time_ns() // 1_000_000
        code, body = verify(topic, payload, self.keys, self.last, now_ms=now, clock=self.clock)
        with self.db:
            self.db.execute("INSERT INTO verdict VALUES (?,?,?)", (now, topic, code))
            if code == "ok":
                write(topic, body)
                self.db.execute("INSERT OR REPLACE INTO counters VALUES (:id,:boot,:seq)", body)
        if code == "ok":
            self.last[body["id"]] = body["boot"], body["seq"]
        print(topic, code, flush=True)
        return code


def main():
    state = Path("state")
    state.mkdir(exist_ok=True)
    keys = {f"{ROOT}/{n}": key(f"{ROOT}/{n}") for n in ("pwr", "env", "gt", "det")}
    collector = Collector(state / "gateway.db", keys, os.getenv("CLOCK", "wall"))
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, "gateway", clean_session=False)
    client.username_pw_set("collector", os.environ["MQTT_COLLECTOR"])

    def subscribe(client, userdata, flags, reason, properties):
        if reason.is_failure:
            raise RuntimeError(str(reason))
        topics = ["pwr/tele", "env/tele", "gt/tele", "det/est", "det/alarm"]
        client.subscribe([(f"bft/v1/{ROOT}/{t}", 1) for t in topics])

    client.on_connect = subscribe
    client.on_message = lambda c, u, msg: collector.receive(msg.topic, msg.payload)
    client.connect_async(HOST, 1883)
    client.loop_forever(retry_first_connection=True)


if __name__ == "__main__":
    main()
