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
    (packet(ts=NOW - 30001), "stale"), (packet(ts=NOW + 5001), "future"),
    (packet(ts=NOW - 30000), "ok"), (packet(ts=NOW + 5000), "ok"),
])
def test_verdict(payload, expected):
    assert verify(TOPIC, payload, KEYS, {}, now_ms=NOW)[0] == expected


def test_priority():
    assert verify("wrong/topic", packet(), KEYS, {})[0] == "id_mismatch"
    assert verify(TOPIC, packet(), KEYS, {NODE: (1, 0)}, now_ms=NOW + 40000)[0] == "replay"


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
