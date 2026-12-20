"""SQLite verdict 읽기 전용 집계, MQTT status/LWT 추적, Prometheus /metrics 출력 검증."""
import json
import sqlite3
import threading
from urllib.request import urlopen

from dashboard.config import load_config
from dashboard.exporter import (
    VERDICT_CODES,
    StatusStore,
    make_metrics_server,
    read_verdict_counts,
    render_metrics,
)


def test_status_store_tracks_allowed_nodes_and_ignores_gt():
    store = StatusStore("lab01", ("fr01",))
    snap0 = store.snapshot()
    assert snap0 == {
        ("lab01", "fr01", "pwr"): 0,
        ("lab01", "fr01", "env"): 0,
        ("lab01", "fr01", "det"): 0,
    }

    assert store.update_from_mqtt("bft/v1/lab01/fr01/pwr/status", b'{"online":true,"fw":"0.1.0"}')
    assert store.update_from_mqtt("bft/v1/lab01/fr01/env/status", b'{"online":true}')
    assert store.update_from_mqtt("bft/v1/lab01/fr01/env/status", b'{"online":false}')

    # 정답(gt) 노드 상태는 절대 수집하지 않는다.
    assert not store.update_from_mqtt("bft/v1/lab01/fr01/gt/status", b'{"online":true}')
    # 잘못된 JSON이나 잘못된 토픽 무시
    assert not store.update_from_mqtt("bft/v1/lab01/fr01/pwr/status", b"not-json")
    assert not store.update_from_mqtt("bft/v1/lab01/fr01/pwr/tele", b'{"online":true}')

    snap = store.snapshot()
    assert snap[("lab01", "fr01", "pwr")] == 1
    assert snap[("lab01", "fr01", "env")] == 0
    assert ("lab01", "fr01", "gt") not in snap


def test_read_verdict_counts_missing_and_populated_db(tmp_path):
    missing = tmp_path / "missing.db"
    empty_counts = read_verdict_counts(missing)
    assert set(empty_counts.keys()) == set(VERDICT_CODES)
    assert all(v == 0 for v in empty_counts.values())

    db_path = tmp_path / "gateway.db"
    conn = sqlite3.connect(db_path)
    conn.execute(
        "CREATE TABLE verdict (received INTEGER, topic TEXT, code TEXT, "
        "id TEXT, boot INTEGER, seq INTEGER, ts INTEGER, payload_sha256 TEXT)"
    )
    rows = [
        (1, "bft/v1/lab01/fr01/env/tele", "ok"),
        (2, "bft/v1/lab01/fr01/pwr/tele", "ok"),
        (3, "bft/v1/lab01/fr01/env/tele", "replay"),
        (4, "bft/v1/lab01/fr01/env/tele", "auth_fail"),
        (5, "bft/v1/lab01/fr01/env/tele", "auth_fail"),
        (6, "bft/v1/lab01/fr01/env/tele", "stale"),
        (7, "bft/v1/lab01/fr01/env/tele", "late"),
        (8, "bft/v1/lab01/fr01/pwr/tele", "late"),
    ]
    conn.executemany(
        "INSERT INTO verdict (received, topic, code) VALUES (?, ?, ?)", rows
    )
    conn.commit()
    conn.close()

    counts = read_verdict_counts(db_path)
    assert "late" in VERDICT_CODES
    assert counts["ok"] == 2
    assert counts["late"] == 2
    assert counts["replay"] == 1
    assert counts["auth_fail"] == 2
    assert counts["stale"] == 1
    assert counts["id_mismatch"] == 0


def test_metrics_http_endpoint_and_prometheus_format(tmp_path):
    db_path = tmp_path / "gateway.db"
    conn = sqlite3.connect(db_path)
    conn.execute("CREATE TABLE verdict (received INTEGER, topic TEXT, code TEXT)")
    conn.execute("INSERT INTO verdict VALUES (1, 'bft/v1/lab01/fr01/env/tele', 'ok')")
    conn.execute("INSERT INTO verdict VALUES (2, 'bft/v1/lab01/fr01/env/tele', 'replay')")
    conn.execute("INSERT INTO verdict VALUES (3, 'bft/v1/lab01/fr01/env/tele', 'late')")
    conn.commit()
    conn.close()

    cfg = load_config({
        "SITE": "lab01",
        "FRIDGES": "fr01",
        "VERDICT_DB_PATH": str(db_path),
        "METRICS_HOST": "127.0.0.1",
        "METRICS_PORT": "0",
    })
    store = StatusStore(cfg.site, cfg.fridges)
    store.update_from_mqtt("bft/v1/lab01/fr01/det/status", json.dumps({"online": True}).encode())

    server = make_metrics_server(cfg, store)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with urlopen(f"http://127.0.0.1:{port}/healthz", timeout=3) as resp:
            assert resp.status == 200
            assert resp.read().strip() == b"ok"

        with urlopen(f"http://127.0.0.1:{port}/metrics", timeout=3) as resp:
            assert resp.status == 200
            body = resp.read().decode("utf-8")
            assert 'bft_node_online{site="lab01",fridge="fr01",node="det"} 1' in body
            assert 'bft_node_online{site="lab01",fridge="fr01",node="pwr"} 0' in body
            assert 'bft_verdict_total{code="ok"} 1' in body
            assert 'bft_verdict_total{code="late"} 1' in body
            assert 'bft_verdict_total{code="replay"} 1' in body
            assert 'node="gt"' not in body
    finally:
        server.shutdown()
        server.server_close()


def test_render_metrics_contains_no_gt():
    out = render_metrics({("lab01", "fr01", "pwr"): 1}, {"ok": 5, "auth_fail": 2})
    assert 'bft_node_online{site="lab01",fridge="fr01",node="pwr"} 1' in out
    assert 'bft_verdict_total{code="auth_fail"} 2' in out
    metric_lines = [line for line in out.splitlines() if line and not line.startswith("#")]
    assert all('node="gt"' not in line for line in metric_lines)
