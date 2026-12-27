import hashlib
import hmac
import json
import secrets
import sqlite3

import pytest

from collector.integrity import verify
from collector.main import Collector, deliver

NODE = "lab01/fr01/env"
TOPIC = f"bft/v1/{NODE}/tele"
KEYS = {NODE: secrets.token_bytes(32)}
NOW = 1700000000000


def packet(**changes):
    values = dict(id=NODE, boot=1, seq=0, ts=NOW, v={"T": None})
    values.update(changes)
    raw = json.dumps(values, separators=(",", ":")).replace("null", "4.120")
    return json.dumps(dict(body=raw, tag=hmac.digest(KEYS[NODE], raw.encode(), "sha256").hex())).encode()


@pytest.mark.parametrize("payload,expected", [
    (b"invalid", "malformed"), (b"{}", "malformed"),
    (packet(seq=True), "malformed"), (packet(v=[]), "malformed"),
    (packet(id="missing"), "unknown_node"),
    (packet().replace(b"4.120", b"4.12"), "auth_fail"),
    (packet(ts=NOW + 5001), "future"), (packet(ts=NOW + 5000), "ok"),
])
def test_verdict(payload, expected):
    assert verify(TOPIC, payload, KEYS, {}, now_ms=NOW)[0] == expected


@pytest.mark.parametrize("role", ["pwr", "env", "gt"])
@pytest.mark.parametrize("age,expected", [
    (30_000, "ok"), (30_001, "late"), (3_600_000, "late"), (3_600_001, "stale"),
])
def test_tele_age(role, age, expected):
    node = f"lab01/fr01/{role}"
    topic = f"bft/v1/{node}/tele"
    payload = packet(id=node, ts=NOW - age)
    code, body = verify(topic, payload, {node: KEYS[NODE]}, {}, now_ms=NOW)
    assert code == expected
    if expected == "stale":
        assert body is None
    else:
        assert body == json.loads(json.loads(payload)["body"])


@pytest.mark.parametrize("role,kind,age,expected", [
    ("det", "est", 30_000, "ok"), ("det", "est", 30_001, "stale"),
    ("det", "alarm", 30_000, "ok"), ("det", "alarm", 30_001, "late"),
    ("det", "alarm", 86_400_000, "late"), ("det", "alarm", 86_400_001, "stale"),
    ("env", "alarm", 30_001, "stale"),
])
def test_detector_age(role, kind, age, expected):
    node = f"lab01/fr01/{role}"
    topic = f"bft/v1/{node}/{kind}"
    code, body = verify(topic, packet(id=node, ts=NOW - age), {node: KEYS[NODE]}, {}, now_ms=NOW)
    assert code == expected
    assert (body is None) == (expected == "stale")


@pytest.mark.parametrize("age", [-5001, 30_001, 3_600_001])
def test_message_clock_skips_freshness(age):
    result = verify(TOPIC, packet(ts=NOW - age), KEYS, {}, now_ms=NOW, clock="message")
    assert result[0] == "ok"


def test_priority():
    assert verify("wrong/topic", packet(), KEYS, {})[0] == "id_mismatch"
    assert verify(TOPIC, packet(), KEYS, {NODE: (1, 0)}, now_ms=NOW + 40000)[0] == "replay"


@pytest.mark.parametrize("role,bucket", [("env", "tele"), ("gt", "gt")])
def test_late_restart_and_delivery(role, bucket, tmp_path, monkeypatch):
    monkeypatch.setattr("collector.main.time.time_ns", lambda: NOW * 1_000_000)
    node = f"lab01/fr01/{role}"
    topic = f"bft/v1/{node}/tele"
    keys = {node: KEYS[NODE]}
    path = tmp_path / "late.db"
    first = Collector(path, keys)
    delayed = packet(id=node, ts=NOW - 3_600_000, seq=1)
    assert first.receive(topic, delayed) == "late"
    assert first.last[node] == (1, 1)
    assert first.receive(topic, delayed) == "replay"
    assert first.receive(topic, packet(id=node, ts=NOW - 3_600_001, seq=2)) == "stale"
    assert first.db.execute("SELECT late FROM pending").fetchall() == [(1,)]
    first.db.close()

    second = Collector(path, keys)
    assert second.last[node] == (1, 1)
    assert second.receive(topic, delayed) == "replay"
    assert second.receive(topic, packet(id=node, seq=2)) == "ok"
    assert second.db.execute("SELECT code FROM verdict ORDER BY rowid").fetchall() == [
        ("late",), ("replay",), ("stale",), ("replay",), ("ok",)]
    writes = []
    monkeypatch.setattr("collector.main.write", lambda target, lines: writes.append((target, lines)))
    assert deliver(second.db)
    assert writes == [(bucket, [
        f"tele,id={node} boot=1i,seq=1i,late=true,v_T=4.12 {NOW - 3_600_000}",
        f"tele,id={node} boot=1i,seq=2i,v_T=4.12 {NOW}",
    ])]
    assert not deliver(second.db)
    second.db.close()


def test_late_alarm_delivery(tmp_path, monkeypatch):
    monkeypatch.setattr("collector.main.time.time_ns", lambda: NOW * 1_000_000)
    node = "lab01/fr01/det"
    topic = f"bft/v1/{node}/alarm"
    collector = Collector(tmp_path / "alarm.db", {node: KEYS[NODE]})
    ts = NOW - 86_400_000
    alarm = packet(id=node, ts=ts, seq=1, v={"module": "power_lost"})
    assert collector.receive(topic, alarm) == "late"
    assert collector.receive(topic, alarm) == "replay"
    est = packet(id=node, ts=NOW - 30_001, seq=2)
    assert collector.receive(f"bft/v1/{node}/est", est) == "stale"
    assert collector.last[node] == (1, 1)

    writes = []
    monkeypatch.setattr("collector.main.write", lambda target, lines: writes.append((target, lines)))
    assert deliver(collector.db)
    assert writes == [("tele", [
        f'alarm,id={node} boot=1i,seq=1i,late=true,v_module="power_lost" {ts}',
    ])]
    assert not deliver(collector.db)
    collector.db.close()


def test_late_counter_failure_rolls_back(monkeypatch):
    monkeypatch.setattr("collector.main.time.time_ns", lambda: NOW * 1_000_000)
    collector = Collector(":memory:", KEYS)
    collector.db.execute("""
        CREATE TRIGGER fail_counter BEFORE INSERT ON counters
        BEGIN SELECT RAISE(ABORT, 'counter failed'); END
    """)
    with pytest.raises(sqlite3.IntegrityError, match="counter failed"):
        collector.receive(TOPIC, packet(ts=NOW - 31_000))
    assert collector.last == {}
    assert collector.db.execute("SELECT count(*) FROM pending").fetchone() == (0,)
    assert collector.db.execute("SELECT count(*) FROM verdict").fetchone() == (0,)
    collector.db.close()


def test_pending_migration_keeps_original_verdict(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE pending (topic TEXT, body TEXT, failed INTEGER)")
    db.execute("INSERT INTO pending VALUES (?, ?, NULL)", (TOPIC, json.loads(packet())["body"]))
    db.commit()
    db.close()
    collector = Collector(path, KEYS)
    writes = []
    monkeypatch.setattr("collector.main.write", lambda bucket, lines: writes.extend(lines))
    assert deliver(collector.db)
    assert writes == [f"tele,id={NODE} boot=1i,seq=0i,v_T=4.12 {NOW}"]
    collector.db.close()


def test_restart(tmp_path, monkeypatch):
    writes = []
    monkeypatch.setattr("collector.main.write", lambda bucket, lines: writes.extend(lines))
    path = tmp_path / "test.db"
    first = Collector(path, KEYS, "message")
    assert first.receive(TOPIC, packet(seq=100)) == "ok"
    first.db.close()
    second = Collector(path, KEYS, "message")
    assert second.receive(TOPIC, packet(seq=100)) == "replay"
    assert second.receive(TOPIC, packet(boot=2)) == "ok"
    assert second.receive(TOPIC, packet(seq=101)) == "replay"
    assert second.receive(TOPIC, b"bad") == "malformed"
    assert deliver(second.db)
    assert not deliver(second.db)
    assert len(writes) == 2
    assert second.db.execute("SELECT count(*) FROM verdict").fetchone() == (5,)
    second.db.close()


def test_verdict_migration_and_evidence(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE verdict (received INTEGER, topic TEXT, code TEXT);
        INSERT INTO verdict VALUES (0, 'old', 'ok');
    """)
    db.close()
    collector = Collector(path, KEYS, "message")
    monkeypatch.setattr("collector.main.write", lambda t, b: None)
    valid = packet()
    cases = [
        (valid, "ok", (NODE, 1, 0, NOW)),
        (valid, "replay", (NODE, 1, 0, NOW)),
        (valid.replace(b"4.120", b"4.12"), "auth_fail", (NODE, 1, 0, NOW)),
        (packet(seq=True), "malformed", (NODE, 1, None, NOW)),
        (b"bad", "malformed", (None,) * 4),
    ]
    for raw, code, fields in cases:
        assert collector.receive(TOPIC, raw) == code
        row = collector.db.execute(
            "SELECT id,boot,seq,ts,payload_sha256 FROM verdict ORDER BY rowid DESC LIMIT 1"
        ).fetchone()
        assert row == (*fields, hashlib.sha256(raw).hexdigest())
    assert collector.db.execute("SELECT * FROM verdict WHERE received=0").fetchone() == (
        0, "old", "ok", None, None, None, None, None)
    collector.db.close()


def test_retry_after_restart(tmp_path, monkeypatch):
    path = tmp_path / "retry.db"
    first = Collector(path, KEYS, "message")
    first.receive(TOPIC, packet())

    def unavailable(bucket, lines):
        raise ConnectionRefusedError()

    monkeypatch.setattr("collector.main.write", unavailable)
    with pytest.raises(ConnectionRefusedError):
        deliver(first.db)
    first.db.close()
    second = Collector(path, KEYS)
    writes = []
    monkeypatch.setattr("collector.main.write", lambda bucket, lines: writes.extend(lines))
    assert deliver(second.db)
    assert writes[0].endswith(f" {NOW}")
    assert second.receive(TOPIC, packet()) == "replay"
    assert not deliver(second.db)
    second.db.close()
