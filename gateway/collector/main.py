import hashlib
import json
import os
import sqlite3
import threading
import time
from http.client import HTTPException
from urllib.error import HTTPError
from pathlib import Path
from urllib.request import Request, urlopen

import paho.mqtt.client as mqtt

from .integrity import verify
from .settings import DB, FRIDGES, HOST, SITE, key
from .topology import collector_topics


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
    bucket = "gt" if topic.endswith("/gt/tele") else "tele"
    req = Request(DB + f"/api/v2/write?org=bft&bucket={bucket}&precision=ms", line.encode(),
                  {"Authorization": "Token " + os.environ["INFLUX_TOKEN"],
                   "Content-Type": "text/plain"})
    with urlopen(req, timeout=10):
        pass


def deliver(db):
    row = db.execute("SELECT rowid, topic, body FROM pending WHERE failed IS NULL ORDER BY rowid LIMIT 1").fetchone()
    if not row:
        return False
    index, topic, body = row
    try:
        write(topic, json.loads(body))
    except (ValueError, OverflowError):
        with db:
            db.execute("UPDATE pending SET failed=-1 WHERE rowid=?", (index,))
        print("InfluxDB 변환 불가", index, flush=True)
    except HTTPError as exc:
        # 한 점의 형식 오류로 이후 표본까지 막지 않는다.
        if exc.code not in (400, 413, 422):
            raise
        with db:
            db.execute("UPDATE pending SET failed=? WHERE rowid=?", (exc.code, index))
        print("InfluxDB 전송 보류", index, exc.code, flush=True)
    else:
        with db:
            db.execute("DELETE FROM pending WHERE rowid=?", (index,))
    return True


def drain(path):
    db = sqlite3.connect(path)
    delay = 1
    while True:
        try:
            if not deliver(db):
                time.sleep(0.1)
            delay = 1
        except (OSError, HTTPException, sqlite3.OperationalError) as exc:
            print(f"InfluxDB 전송 대기 ({type(exc).__name__}), {delay}초 뒤 재시도", flush=True)
            time.sleep(delay)
            delay = min(delay * 2, 10)


class Collector:
    def __init__(self, path, keys, clock="wall"):
        self.db = sqlite3.connect(path)
        self.db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS pending (topic TEXT, body TEXT, failed INTEGER);
            CREATE TABLE IF NOT EXISTS verdict (received INTEGER, topic TEXT, code TEXT);
            CREATE TABLE IF NOT EXISTS counters (id TEXT PRIMARY KEY, boot INTEGER, seq INTEGER);
        """)
        columns = {row[1] for row in self.db.execute("PRAGMA table_info(verdict)")}
        for column in ("id TEXT", "boot INTEGER", "seq INTEGER", "ts INTEGER", "payload_sha256 TEXT"):
            if column.split()[0] not in columns:
                self.db.execute(f"ALTER TABLE verdict ADD COLUMN {column}")
        self.last = {i: (b, s) for i, b, s in self.db.execute("SELECT * FROM counters")}
        self.keys = keys
        self.clock = clock

    def receive(self, topic, payload):
        now = time.time_ns() // 1_000_000
        evidence = dict.fromkeys(("id", "boot", "seq", "ts"))
        code, body = verify(topic, payload, self.keys, self.last, now_ms=now,
                            clock=self.clock, evidence=evidence)
        with self.db:
            self.db.execute("""
                INSERT INTO verdict (received, topic, code, id, boot, seq, ts, payload_sha256)
                VALUES (:received, :topic, :code, :id, :boot, :seq, :ts, :payload_sha256)
            """, dict(received=now, topic=topic, code=code, **evidence,
                      payload_sha256=hashlib.sha256(payload).hexdigest()))
            if code == "ok":
                self.db.execute("INSERT INTO pending(topic,body) VALUES (?,?)", (topic, json.dumps(body)))
                self.db.execute("INSERT OR REPLACE INTO counters VALUES (:id,:boot,:seq)", body)
        if code == "ok":
            self.last[body["id"]] = body["boot"], body["seq"]
        print(topic, code, flush=True)
        return code


def main():
    state = Path("state")
    state.mkdir(exist_ok=True)
    keys = {f"{SITE}/{f}/{n}": key(f"{SITE}/{f}/{n}")
            for f in FRIDGES for n in ("pwr", "env", "gt", "det")}
    collector = Collector(state / "gateway.db", keys, os.getenv("CLOCK", "wall"))
    threading.Thread(target=drain, args=(state / "gateway.db",), daemon=True).start()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, "gateway", clean_session=False)
    client.username_pw_set("collector", os.environ["MQTT_COLLECTOR"])

    def subscribe(client, userdata, flags, reason, properties):
        if reason.is_failure:
            raise RuntimeError(str(reason))
        client.subscribe([(topic, 1) for topic in collector_topics(SITE, FRIDGES)])

    client.on_connect = subscribe
    client.on_message = lambda c, u, msg: collector.receive(msg.topic, msg.payload)
    client.connect_async(HOST, 1883)
    client.loop_forever(retry_first_connection=True)


if __name__ == "__main__":
    main()
