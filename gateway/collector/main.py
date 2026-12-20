import hashlib
import json
import os
import sqlite3
import threading
import time
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import paho.mqtt.client as mqtt
from dotenv import dotenv_values

from .integrity import verify
from .settings import DB, FRIDGES, HOST, MQTT_CA, MQTT_PORT, SITE, key
from .topology import collector_topics

BATCH_SIZE = int(os.getenv("INFLUX_BATCH_SIZE", "500"))
if not 1 <= BATCH_SIZE <= 5000:
    raise ValueError("INFLUX_BATCH_SIZE는 1~5000 범위여야 합니다")
POLL_MS = int(os.getenv("INFLUX_POLL_MS", "100"))
if not 1 <= POLL_MS <= 60000:
    raise ValueError("INFLUX_POLL_MS는 1~60000 범위여야 합니다")


def line_protocol(topic, body, *, late=False):
    # 복합 값은 JSON 문자열로 저장한다.
    fields = [f"boot={body['boot']}i", f"seq={body['seq']}i"]
    if late:
        fields.append("late=true")
    for name, value in body["v"].items():
        if value is None or not name.isascii() or not name.isidentifier():
            continue
        if isinstance(value, dict):
            value = json.dumps(value, ensure_ascii=False)
        if type(value) in (float, int):
            value = float(value)
        fields.append(f"v_{name}={json.dumps(value, ensure_ascii=False, allow_nan=False)}")
    kind = topic.rsplit("/", 1)[1]
    return f"{kind},id={body['id']} {','.join(fields)} {body['ts']}"


def write(bucket, lines):
    payload = "\n".join(lines).encode()
    req = Request(DB + f"/api/v2/write?org=bft&bucket={bucket}&precision=ms", payload,
                  {"Authorization": "Token " + os.environ["INFLUX_WRITE_TOKEN"],
                   "Content-Type": "text/plain"})
    with urlopen(req, timeout=10):
        pass


def hold(db, index, code):
    with db:
        db.execute("UPDATE pending SET failed=? WHERE rowid=?", (code, index))
    print("InfluxDB 전송 보류", index, code, flush=True)


def send_batch(db, bucket, points):
    try:
        write(bucket, [line for _, line in points])
    except HTTPError as exc:
        if exc.code in (401, 403):
            reason = "인증 실패, 토큰 확인" if exc.code == 401 else "접근 거부, 버킷 쓰기 권한 확인"
            print(f"InfluxDB HTTP {exc.code} ({bucket}) {reason}", flush=True)
        if exc.code not in (400, 413, 422):
            raise
        if len(points) == 1:
            hold(db, points[0][0], exc.code)
        elif exc.code == 400:
            # 구문 오류가 난 버킷 묶음에서만 전 행을 개별 확인한다.
            for point in points:
                send_batch(db, bucket, [point])
        else:
            # 크기 초과나 부분 거부는 이분할해 정상 행을 일괄 보류하지 않는다.
            mid = len(points) // 2
            send_batch(db, bucket, points[:mid])
            send_batch(db, bucket, points[mid:])
    else:
        # HTTP 대기 중에는 SQLite 쓰기 잠금을 잡지 않는다.
        with db:
            db.executemany("DELETE FROM pending WHERE rowid=?", [(i,) for i, _ in points])


def deliver(db):
    rows = db.execute(
        "SELECT rowid, topic, body, late FROM pending WHERE failed IS NULL ORDER BY rowid LIMIT ?",
        (BATCH_SIZE,),
    ).fetchall()
    batches = {}
    for index, topic, body, late in rows:
        try:
            line = line_protocol(topic, json.loads(body), late=late)
        except (ValueError, OverflowError, TypeError, KeyError, AttributeError):
            hold(db, index, -1)
            continue
        bucket = "gt" if topic.endswith("/gt/tele") else "tele"
        batches.setdefault(bucket, []).append((index, line))
    for bucket, points in batches.items():
        send_batch(db, bucket, points)
    return bool(rows)


def drain(path):
    db = sqlite3.connect(path)
    delay = 1
    while True:
        try:
            if not deliver(db):
                time.sleep(POLL_MS / 1000)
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
            CREATE TABLE IF NOT EXISTS pending (
                topic TEXT, body TEXT, failed INTEGER, late INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS verdict (received INTEGER, topic TEXT, code TEXT);
            CREATE TABLE IF NOT EXISTS counters (id TEXT PRIMARY KEY, boot INTEGER, seq INTEGER);
        """)
        # v1.1 대기열은 모두 ok다. 재시도 시점과 무관하게 수신 판정을 보존한다.
        if "late" not in {row[1] for row in self.db.execute("PRAGMA table_info(pending)")}:
            self.db.execute("ALTER TABLE pending ADD COLUMN late INTEGER NOT NULL DEFAULT 0")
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
        accepted = code in ("ok", "late")
        with self.db:
            self.db.execute("""
                INSERT INTO verdict (received, topic, code, id, boot, seq, ts, payload_sha256)
                VALUES (:received, :topic, :code, :id, :boot, :seq, :ts, :payload_sha256)
            """, dict(received=now, topic=topic, code=code, **evidence,
                      payload_sha256=hashlib.sha256(payload).hexdigest()))
            if accepted:
                self.db.execute("INSERT INTO pending(topic,body,late) VALUES (?,?,?)",
                                (topic, json.dumps(body), code == "late"))
                self.db.execute("INSERT OR REPLACE INTO counters VALUES (:id,:boot,:seq)", body)
        if accepted:
            self.last[body["id"]] = body["boot"], body["seq"]
        print(topic, code, flush=True)
        return code


def main():
    if not os.getenv("INFLUX_WRITE_TOKEN"):
        token = dotenv_values("influx-secrets/write/.env").get("INFLUX_WRITE_TOKEN")
        if not token:
            raise SystemExit("INFLUX_WRITE_TOKEN 없음. buckets 초기화 결과를 확인하세요.")
        os.environ["INFLUX_WRITE_TOKEN"] = token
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
    if MQTT_CA:
        client.tls_set(ca_certs=MQTT_CA)
    client.connect_async(HOST, MQTT_PORT)
    client.loop_forever(retry_first_connection=True)


if __name__ == "__main__":
    main()
