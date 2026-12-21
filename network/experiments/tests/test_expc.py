"""EXP-C 표본 구성, 집계, 임시 브로커 왕복 검증."""
import csv
import json
import os
import secrets
from collections import Counter

import pytest

from network.experiments import expc
from network.experiments.__main__ import main


def test_paired_modes_and_envelope(tmp_path):
    keys = {f"lab01/fr01/{n}": secrets.token_bytes(32) for n in ("pwr", "env")}
    messages = expc.trace(tmp_path, 2026, keys)
    assert len(messages) == 1050
    assert Counter(topic.split("/")[-2] for topic, _ in messages[50:]) == {"env": 500, "pwr": 500}
    topic, body = messages[0]
    for mode in expc.MODES:
        key = expc.key_for(topic, keys, mode)
        payload = expc.encode(body, key)
        assert expc.decode(payload, key) == body
        if mode in ("plain", "tls"):
            assert payload == body.encode()
        else:
            assert json.loads(payload)["body"] == body
            with pytest.raises(ValueError):
                expc.decode(payload, secrets.token_bytes(32))


def test_schedule_and_percentiles():
    runs = list(expc.schedule(2026))
    assert runs == list(expc.schedule(2026)) != list(expc.schedule(2027))
    assert len(runs) == 220
    assert len(set(runs)) == len(runs)
    for i in range(0, len(runs), 4):
        assert {m for _, _, m in runs[i:i + 4]} == set(expc.MODES)
    rows = [dict(conn_pattern=p, sec_mode=m, scenario_id="test", payload_bytes=None,
                 connect_ms=i, e2e_latency_ms=None) for p, i, m in runs]
    for result in expc.summary(rows):
        assert result["e2e_latency_ms_p50"] is None
        if result["conn_pattern"] == "reconnect":
            assert result["connect_ms_n"] == 50
            assert result["connect_ms_p95"] == 48 and result["connect_ms_p99"] == 50


def test_no_overwrite_or_external_target(tmp_path):
    with pytest.raises(SystemExit):
        main(["expc", "--output", str(tmp_path)])
    with pytest.raises(SystemExit):
        main(["expc", "--output", str(tmp_path / "new"), "--host", "example.org"])
    assert not list(tmp_path.iterdir())


@pytest.mark.skipif(os.getenv("BFT_EXPC_LIVE") != "1", reason="전용 루프백 브로커 시험")
def test_broker_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(expc, "COUNT", 10)
    monkeypatch.setattr(expc, "TRIALS", 1)
    monkeypatch.setattr(expc, "RECONNECTS", 2)
    out = tmp_path / "output"
    assert main(["expc", "--output", str(out)]) == 0
    assert {p.name for p in out.iterdir()} == {"overhead_metrics.csv", "summary.csv"}
    with (out / "overhead_metrics.csv").open(encoding="utf8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 48
    assert sum(bool(r["connect_ms"]) for r in rows) == 12
    assert all(not r["esp32_power_mw"] and not r["wire_bytes"] for r in rows)
    for mode in expc.MODES:
        data = [r for r in rows if r["sec_mode"] == mode and r["conn_pattern"] == "persistent"]
        assert [int(r["sample"]) for r in data] == list(range(1, 11))
        assert all(float(r["e2e_latency_ms"]) > 0 for r in data)
