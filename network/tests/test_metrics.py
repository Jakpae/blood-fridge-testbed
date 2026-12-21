import csv
import json
import sqlite3
from unittest.mock import patch

import pytest

from network.__main__ import main, target
from network.metrics import Observations, topics, verdicts

PWR, ENV = topics("lab01", "fr01")


@pytest.mark.parametrize("username,identity", [
    ("eval", "eval"), ("dashboard", "bft-dashboard-bridge"),
    ("fr02-det", "det-lab02-fr02"), ("fr02-gt", "emu-lab02-fr02-gt"),
    ("fr02-pwr", "lab02-fr02-pwr"), ("fr02-env", "lab02-fr02-env"),
    ("test-observer", ""), (None, ""),
])
def test_observe_account_id(monkeypatch, username, identity):
    monkeypatch.setenv("BFT_OBSERVER_PASSWORD", "test-only")
    args = ["observe", "--site", "lab02", "--clock", "wall"]
    if username:
        args.extend(["--username", username])
    with patch("network.__main__.mqtt.Client") as factory:
        client = factory.return_value
        client.connect.side_effect = ConnectionRefusedError("시험 종료")
        with pytest.raises(SystemExit) as exc:
            main(args)
        assert exc.value.code == 2
        client.connect.assert_called_once_with("127.0.0.1", 1883)
        assert factory.call_args.kwargs["client_id"] == identity
        assert factory.call_args.kwargs["clean_session"] is True
        if username:
            client.username_pw_set.assert_called_once_with(username, "test-only")
        else:
            client.username_pw_set.assert_not_called()


@pytest.mark.parametrize("options", [[], ["--cafile", "unused.crt"]])
def test_observe_rejects_collector_before_connect(monkeypatch, capsys, options):
    monkeypatch.setenv("BFT_OBSERVER_PASSWORD", "test-only")
    with patch("network.__main__.mqtt.Client") as factory, pytest.raises(SystemExit) as exc:
        main(["observe", "--username", "collector", "--clock", "wall", *options])
    assert exc.value.code == 2
    assert "collector는 수집기 전용" in capsys.readouterr().err
    factory.assert_not_called()


@pytest.mark.parametrize("host", [
    "10.42.1.1", "10.41.255.255", "192.168.1.1", "0.0.0.0", "203.0.113.20",
    "example.org", "localhost.example", "localhost.", "127.1", "127.0.0.2", "2130706433",
    "::ffff:10.42.0.1", "2001:db8::1", "10.42.0.1:1883", "10.42.0.1%eth0",
])
def test_reject_before_connect(host):
    with patch("network.__main__.mqtt.Client") as client, pytest.raises(SystemExit) as exc:
        main(["observe", "--host", host, "--clock", "message"])
    assert exc.value.code == 2
    client.assert_not_called()


@pytest.mark.parametrize("host", ["127.0.0.1", "::1", "10.42.0.1", "10.42.0.254"])
def test_local(host):
    assert target("localhost") == "127.0.0.1"
    assert target(host) == host


def test_topic_scope():
    with pytest.raises(ValueError):
        topics("lab01", "+")
    assert [PWR, ENV] == ["bft/v1/lab01/fr01/pwr/tele", "bft/v1/lab01/fr01/env/tele"]


def test_observation():
    obs = Observations()
    for boot, seq in [(1, 1), (1, 4), (1, 2), (1, 2), (2, 0)]:
        raw = json.dumps(dict(id="lab01/fr01/pwr", boot=boot, seq=seq, ts=500, v={}))
        payload = json.dumps(dict(body=raw, tag="0" * 64)).encode()
        obs.add(PWR, payload, 530)
    for value in [b"{}", b"[]", b"bad", b"null"]:
        obs.add(PWR, value, 550)
    obs.add(ENV, payload, 550)
    result = obs.summary()
    assert result["samples"] == result["invalid"] == 5
    assert result["seq_missing"] == result["duplicates"] == 1
    assert result["seq_missing_ratio"] == 1 / 5
    assert result["age_p95_ms"] == 30
    assert result["payload_bytes_mean"] == len(payload)
    assert result["envelope_bytes_mean"] == len(payload) - len(raw.encode())


def test_read_only_and_clock(tmp_path, capsys):
    path = tmp_path / "판정 #1.db"
    with pytest.raises(sqlite3.OperationalError):
        verdicts(path, [PWR, ENV], 0, 1, "wall")
    assert not path.exists()
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE verdict(received INTEGER, topic TEXT, code TEXT, ts INTEGER)")
    db.executemany("INSERT INTO verdict VALUES (?,?,?,?)", [
        (31000, PWR, "stale", 0), (31001, PWR, "ok", 30000),
        (31002, PWR, "replay", None), (31003, PWR, "auth_fail", None),
        (31003, PWR, "late", 1),
        (31004, ENV, "ok", 30000), (31005, PWR, "stale", 0),
        (31001, "bft/v1/lab01/fr02/pwr/tele", "ok", 30000)])
    db.commit()
    db.close()
    original = path.read_bytes()
    main(["verdict", str(path), "--clock", "wall", "--start-ms", "31000", "--stop-ms", "31004"])
    pwr, env = csv.DictReader(capsys.readouterr().out.splitlines())
    assert pwr["total"] == "5" and pwr["stale_ratio"] == "0.2"
    assert pwr["late"] == "1" and pwr["late_ratio"] == "0.2"
    assert pwr["auth_fail"] == pwr["replay"] == "1" and pwr["other"] == "0"
    assert pwr["age_samples"] == "3" and pwr["age_p99_ms"] == "31002"
    assert env["total"] == "0" and env["stale_ratio"] == env["late_ratio"] == ""
    row = verdicts(path, [PWR, ENV], 31000, 31004, "message")[0]
    assert row["late"] == 1 and row["other"] == 0
    assert row["age_mean_ms"] is row["stale_ratio"] is row["late_ratio"] is None
    assert path.read_bytes() == original


def test_replay_duplicates_are_a_subset_within_topic_and_window(tmp_path):
    path = tmp_path / "verdict.db"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE verdict(received, topic, code, ts, payload_sha256)")
        db.executemany("INSERT INTO verdict VALUES (?,?,?,?,?)", [
            (0, PWR, "ok", 0, "old"), (1, PWR, "ok", 0, "a"),
            (1, PWR, "replay", 0, "a"), (2, PWR, "replay", 0, "old"),
            (2, ENV, "replay", 0, "a"), (3, PWR, "replay", 0, None)])
    pwr, env = verdicts(path, [PWR, ENV], 1, 4, "message")
    assert pwr["total"] == 4 and pwr["replay"] == 3 and pwr["other"] == 0
    assert pwr["replay_duplicate"] == 1 and pwr["replay_hash_unknown"] == 1
    assert env["replay_duplicate"] == 0
