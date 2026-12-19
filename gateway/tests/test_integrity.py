import hmac
import json
import secrets

import pytest

from collector.integrity import verify
from collector.main import Collector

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
    monkeypatch.setattr("collector.main.write", lambda t, b: writes.append(b))
    path = tmp_path / "test.db"
    first = Collector(path, KEYS, "message")
    assert first.receive(TOPIC, packet(seq=100)) == "ok"
    first.db.close()
    second = Collector(path, KEYS, "message")
    assert second.receive(TOPIC, packet(seq=100)) == "replay"
    assert second.receive(TOPIC, packet(boot=2)) == "ok"
    assert second.receive(TOPIC, packet(seq=101)) == "replay"
    assert second.receive(TOPIC, b"bad") == "malformed"
    assert len(writes) == 2
    assert second.db.execute("SELECT count(*) FROM verdict").fetchone() == (5,)
    second.db.close()
