"""게이트웨이 SQLite verdict(읽기 전용) 및 MQTT 노드 status를 Prometheus 형식으로 노출한다."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
import threading
from urllib.parse import quote

from .config import ALLOWED_STATUS_NODES, DashboardConfig

# docs/interfaces.md 6장 무결성 검증 결과 코드 전체 (v1.2)
VERDICT_CODES = (
    "ok",
    "late",
    "malformed",
    "unknown_node",
    "id_mismatch",
    "auth_fail",
    "replay",
    "stale",
    "future",
)


class StatusStore:
    """MQTT retain + LWT 기반 노드 온라인 상태 저장소 (pwr, env, det만 허용)."""

    def __init__(self, site: str, fridges: tuple[str, ...]):
        self._lock = threading.Lock()
        self._state: dict[tuple[str, str, str], int] = {
            (site, fridge, node): 0
            for fridge in fridges
            for node in ALLOWED_STATUS_NODES
        }

    def update_from_mqtt(self, topic: str, payload: bytes, prefix: str = "bft/v1") -> bool:
        parts = topic.split("/")
        prefix_parts = prefix.split("/")
        if len(parts) != len(prefix_parts) + 4:
            return False
        if parts[: len(prefix_parts)] != prefix_parts or parts[-1] != "status":
            return False
        site, fridge, node = parts[-4], parts[-3], parts[-2]
        if node not in ALLOWED_STATUS_NODES:
            # gt 노드의 상태는 대시보드에 절대 노출하지 않는다.
            return False
        try:
            data = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return False
        if not isinstance(data, dict) or not isinstance(data.get("online"), bool):
            return False
        with self._lock:
            self._state[(site, fridge, node)] = 1 if data["online"] else 0
        return True

    def snapshot(self) -> dict[tuple[str, str, str], int]:
        with self._lock:
            return dict(self._state)


def read_verdict_counts(db_path: str | Path) -> dict[str, int]:
    """게이트웨이 SQLite verdict 테이블을 읽기 전용으로 조회해 코드별 개수를 반환한다."""
    counts = {code: 0 for code in VERDICT_CODES}
    path = Path(db_path)
    if not path.exists():
        return counts
    uri = f"file:{quote(str(path.resolve()))}?mode=ro"
    try:
        conn = sqlite3.connect(uri, uri=True, timeout=2.0)
        try:
            rows = conn.execute("SELECT code, COUNT(*) FROM verdict GROUP BY code").fetchall()
            for code, cnt in rows:
                if code is not None:
                    counts[str(code)] = int(cnt)
        finally:
            conn.close()
    except sqlite3.Error:
        return counts
    return counts


def _escape_label(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def render_metrics(status: dict[tuple[str, str, str], int], verdicts: dict[str, int]) -> str:
    """Prometheus text exposition format 0.0.4 출력."""
    lines = [
        "# HELP bft_node_online MQTT status/LWT node online state (1=online, 0=offline; gt excluded)",
        "# TYPE bft_node_online gauge",
    ]
    for (site, fridge, node), val in sorted(status.items()):
        lines.append(
            f'bft_node_online{{site="{_escape_label(site)}",'
            f'fridge="{_escape_label(fridge)}",'
            f'node="{_escape_label(node)}"}} {val}'
        )
    lines.extend([
        "# HELP bft_verdict_total Gateway collector integrity verdict count by code",
        "# TYPE bft_verdict_total counter",
    ])
    for code, cnt in sorted(verdicts.items()):
        lines.append(f'bft_verdict_total{{code="{_escape_label(code)}"}} {cnt}')
    lines.append("")
    return "\n".join(lines)


def make_metrics_server(
    cfg: DashboardConfig,
    status_store: StatusStore,
) -> ThreadingHTTPServer:
    """/metrics 와 /healthz 를 제공하는 경량 HTTP 서버를 생성한다."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path == "/healthz":
                body = b"ok\n"
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if self.path == "/metrics":
                verdicts = read_verdict_counts(cfg.verdict_db_path)
                text = render_metrics(status_store.snapshot(), verdicts)
                body = text.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self.send_response(404)
            self.end_headers()

        def log_message(self, fmt: str, *args) -> None:  # noqa: D401
            return

    return ThreadingHTTPServer((cfg.metrics_host, cfg.metrics_port), Handler)
