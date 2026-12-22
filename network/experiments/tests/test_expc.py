"""EXP-C 표본 구성, 집계, 임시 브로커 왕복 검증."""
import csv
import json
import os
import secrets
import socket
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
    assert len(runs) == 320
    assert len(set(runs)) == len(runs)
    for i in range(0, len(runs), 4):
        assert {m for _, _, m in runs[i:i + 4]} == set(expc.MODES)
    rows = [dict(conn_pattern=p, sec_mode=m, scenario_id="test", payload_bytes=None,
                 connect_ms=i, e2e_latency_ms=None) for p, i, m in runs]
    for result in expc.summary(rows):
        assert result["e2e_latency_ms_p50"] is None
        if result["conn_pattern"] == "reconnect":
            assert result["connect_ms_n"] == 50
            assert result["connect_ms_p95"] == 48 and result["connect_ms_p99"] is None
            assert result["connect_ms_max"] == 50
        else:
            assert result["connect_ms_n"] == 30 and result["connect_ms_max"] == 30
            assert result["connect_ms_p95"] == 29 and result["connect_ms_p99"] is None


@pytest.mark.parametrize("count,p95,p99", [(19, None, None), (20, 19, None),
                                            (99, 95, None), (100, 95, 99)])
def test_tail_minimum(count, p95, p99):
    rows = [dict(conn_pattern="persistent", sec_mode="plain", scenario_id="C-01", payload_bytes=50,
                 connect_ms=None, e2e_latency_ms=i) for i in range(1, count + 1)]
    row = next(expc.summary(rows))
    assert row["e2e_latency_ms_p95"] == p95 and row["e2e_latency_ms_p99"] == p99
    assert row["e2e_latency_ms_max"] == count


def test_pair_by_trial_not_execution_order():
    rows = []
    for trial, shift in enumerate([100, 1, 20, 200], 1):
        for order, mode in enumerate(("hmac", "plain") if trial % 2 else ("plain", "hmac")):
            for latency in (1, 2, 800):
                rows.append(dict(conn_pattern="persistent", trial=trial, sec_mode=mode, order=order,
                                 seed=2026, scenario_id=expc.MODES[mode], connect_ms=None, payload_bytes=50,
                                 e2e_latency_ms=shift + latency + (3 if mode == "hmac" else 0)))
    trials = list(expc.trial_summary(rows))
    assert len(trials) == 8 and trials[0]["e2e_latency_ms_median"] == 105
    pair, = expc.paired_summary(trials, 2026)
    assert pair["baseline"] == "plain" and pair["sec_mode"] == "hmac"
    assert pair["pairs"] == 4 and pair["resamples"] == 10000
    assert pair["ci95_low_ms"] == pair["median_difference_ms"] == pair["ci95_high_ms"] == 3


def test_csv_without_mqtt(tmp_path, monkeypatch):
    from contextlib import nullcontext

    def fake_measure(cert, keys, messages, seed):
        for order, (pattern, trial, mode) in enumerate(expc.schedule(seed)):
            yield dict(scenario_id=expc.MODES[mode], conn_pattern=pattern, sec_mode=mode, order=order,
                       trial=trial, seed=seed, payload_bytes=50, connect_ms=trial,
                       e2e_latency_ms=trial if pattern == "persistent" else None)

    monkeypatch.setattr(expc, "broker", lambda folder: nullcontext())
    monkeypatch.setattr(expc, "trace", lambda *args: [])
    monkeypatch.setattr(expc, "measure", fake_measure)
    monkeypatch.setattr(expc.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(expc.platform, "machine", lambda: "arm64")
    monkeypatch.setattr(expc.subprocess, "check_output", lambda *a, **kw: "Apple M1\n")
    monkeypatch.setattr(expc.psutil, "cpu_percent", lambda: 12.5)
    out = tmp_path / "output"
    main(["expc", "--output", str(out)])

    def read(name):
        with (out / name).open(encoding="utf8", newline="") as stream:
            return list(csv.DictReader(stream))

    assert len(read("trial_summary.csv")) == 320
    assert len(read("paired_summary.csv")) == 18
    assert read("cpu.csv")[0]["cpu_percent"] == "12.5"
    for row in read("summary.csv"):
        assert row["architecture"] == "arm64" and row["cpu_name"] == "Apple M1"
        assert float(row["cpu_mean_percent"]) == pytest.approx(12.5)
        assert row["connect_ms_p99"] == "" and row["connect_ms_max"]


def test_no_overwrite_or_external_target(tmp_path):
    with pytest.raises(SystemExit):
        main(["expc", "--output", str(tmp_path)])
    with pytest.raises(SystemExit):
        main(["expc", "--output", str(tmp_path / "new"), "--host", "example.org"])
    assert not list(tmp_path.iterdir())


@pytest.mark.skipif(os.getenv("BFT_EXPC_LIVE") != "1", reason="전용 루프백 브로커 시험")
@pytest.mark.parametrize("port", [1883, 8883])
def test_busy_port_still_rejected(tmp_path, port):
    with socket.socket() as listener:
        listener.bind((expc.HOST, port))
        listener.listen()
        with pytest.raises(OSError), expc.broker(tmp_path):
            pytest.fail("사용 중인 포트에 브로커를 시작했습니다")
    assert not list(tmp_path.iterdir())


@pytest.mark.skipif(os.getenv("BFT_EXPC_LIVE") != "1", reason="전용 루프백 브로커 시험")
def test_consecutive_broker_roundtrips(tmp_path, monkeypatch):
    monkeypatch.setattr(expc, "COUNT", 10)
    monkeypatch.setattr(expc, "TRIALS", 1)
    monkeypatch.setattr(expc, "RECONNECTS", 2)
    for seed in (2026, 2027):
        out = tmp_path / str(seed)
        assert main(["expc", "--seed", str(seed), "--output", str(out)]) == 0
        check_roundtrip(out, seed)


def check_roundtrip(out, seed):
    assert {p.name for p in out.iterdir()} == {
        "overhead_metrics.csv", "summary.csv", "trial_summary.csv", "paired_summary.csv", "cpu.csv"}
    with (out / "overhead_metrics.csv").open(encoding="utf8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 48 and all(int(r["seed"]) == seed for r in rows)
    assert sum(bool(r["connect_ms"]) for r in rows) == 12
    assert all(not r["esp32_power_mw"] and not r["wire_bytes"] for r in rows)
    for mode in expc.MODES:
        data = [r for r in rows if r["sec_mode"] == mode and r["conn_pattern"] == "persistent"]
        assert [int(r["sample"]) for r in data] == list(range(1, 11))
        assert all(float(r["e2e_latency_ms"]) > 0 for r in data)
