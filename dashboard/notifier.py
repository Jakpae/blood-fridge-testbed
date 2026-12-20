"""det/alarm 서명 검증(docs/interfaces.md v1.1) 및 텔레그램·이메일(SMTP) 경보 알림."""
from datetime import datetime, timezone
from email.message import EmailMessage
import hmac
import importlib.util
import json
import os
from pathlib import Path
import smtplib
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .config import DashboardConfig

GATEWAY_INTEGRITY = (
    Path(__file__).resolve().parent.parent / "gateway" / "collector" / "integrity.py"
)
ALARM_FUTURE_MS = 5_000


def _invalid_constant(value):
    raise ValueError(value)


def _fallback_verify(topic, payload, verifiers, last, *, now_ms=None, clock="wall"):
    """gateway/collector/integrity.py가 없을 때 사용하는 동일 규약(v1.1) 검증 구현."""
    try:
        envelope = json.loads(payload.decode("utf-8"))
        raw = envelope["body"]
        if not isinstance(raw, str):
            return "malformed", None
        body = json.loads(raw, parse_constant=_invalid_constant)
        if not isinstance(body, dict):
            return "malformed", None
        tag = envelope["tag"]
        if not isinstance(tag, str):
            return "malformed", None
        node = body["id"]
        if not isinstance(node, str) or not isinstance(body["v"], dict):
            return "malformed", None
        if any(type(body[k]) is not int or not 0 <= body[k] < 2**63 for k in ("boot", "seq", "ts")):
            return "malformed", None
        data = raw.encode("utf-8")
    except (KeyError, TypeError, ValueError, RecursionError):
        return "malformed", None

    if node not in verifiers:
        return "unknown_node", None
    if topic.rpartition("/")[0] != "bft/v1/" + node:
        return "id_mismatch", None
    expected = hmac.digest(verifiers[node], data, "sha256").hex()
    if not tag.isascii() or not hmac.compare_digest(tag, expected):
        return "auth_fail", None
    if (body["boot"], body["seq"]) <= last.get(node, (-1, -1)):
        return "replay", None
    if clock == "wall":
        age = (time.time_ns() // 1_000_000 if now_ms is None else now_ms) - body["ts"]
        if age > 30_000:
            return "stale", None
        if age < -ALARM_FUTURE_MS:
            return "future", None
    return "ok", body


def _load_verifier():
    if GATEWAY_INTEGRITY.exists():
        spec = importlib.util.spec_from_file_location("bft_gateway_integrity", GATEWAY_INTEGRITY)
        if spec is not None and spec.loader is not None:
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod.verify, "gateway"
    return _fallback_verify, "fallback"


_gateway_verify, VERIFY_SOURCE = _load_verifier()


def _parse_unsigned_alarm(topic: str, payload: bytes, last: dict, prefix: str) -> tuple[str, dict | None]:
    """NOTIFY_ALLOW_UNSIGNED=1 시험 모드 전용: 서명 검증만 생략하고 나머지 규약을 검사한다."""
    try:
        envelope = json.loads(payload.decode("utf-8"))
        raw = envelope["body"]
        if not isinstance(raw, str):
            return "malformed", None
        body = json.loads(raw, parse_constant=_invalid_constant)
        if not isinstance(body, dict):
            return "malformed", None
        node = body["id"]
        if not isinstance(node, str) or not isinstance(body["v"], dict):
            return "malformed", None
        if any(type(body[k]) is not int or not 0 <= body[k] < 2**63 for k in ("boot", "seq", "ts")):
            return "malformed", None
    except (KeyError, TypeError, ValueError, RecursionError):
        return "malformed", None

    if topic.rpartition("/")[0] != f"{prefix}/{node}":
        return "id_mismatch", None
    if (body["boot"], body["seq"]) <= last.get(node, (-1, -1)):
        return "replay", None
    return "ok", body


def verify_alarm_envelope(
    topic: str,
    payload: bytes,
    verifiers: dict[str, bytes],
    last: dict[str, tuple[int, int]],
    *,
    now_ms: int | None = None,
    max_age_ms: int = 300_000,
    allow_unsigned: bool = False,
    prefix: str = "bft/v1",
) -> tuple[str, dict | None]:
    """docs/interfaces.md v1.1 순서대로 det/alarm 봉투를 검증한다 (기본 fail-closed).

    - 1~5단계(malformed, unknown_node, id_mismatch, auth_fail, replay)는 gateway verify()를 따른다.
    - 6~7단계(신선도)는 알림 특성상 max_age_ms(기본 5분) 초과를 stale, +5초 초과를 future로 거부한다.
    - 키가 없을 때는 기본 unknown_node로 거부하며, allow_unsigned=True일 때만 시험용으로 허용한다.
    """
    if not topic.endswith("/det/alarm"):
        return "id_mismatch", None

    code, body = _gateway_verify(topic, payload, verifiers, last, clock="message")
    if code == "unknown_node" and allow_unsigned:
        code, body = _parse_unsigned_alarm(topic, payload, last, prefix)
    if code != "ok" or body is None:
        return code, None

    now = time.time_ns() // 1_000_000 if now_ms is None else now_ms
    age = now - body["ts"]
    if age > max_age_ms:
        return "stale", None
    if age < -ALARM_FUTURE_MS:
        return "future", None
    return "ok", body


def format_alarm_message(body: dict) -> tuple[str, str]:
    """경보 제목과 본문 문자열을 생성한다."""
    v = body["v"]
    node_id = body["id"]
    module = v.get("module", "unknown")
    sensors = v.get("sensors", "?")
    t_rep = v.get("T_rep")
    t_est = v.get("T_est")
    onset_ts = v.get("onset_ts")
    if isinstance(onset_ts, (int, float)):
        onset_str = datetime.fromtimestamp(onset_ts / 1000.0, tz=timezone.utc).strftime(
            "%Y-%m-%d %H:%M:%S UTC"
        )
    else:
        onset_str = "알 수 없음"

    t_rep_str = f"{t_rep:.2f} °C" if isinstance(t_rep, (int, float)) else "N/A"
    t_est_str = f"{t_est:.2f} °C" if isinstance(t_est, (int, float)) else "N/A"

    subject = f"[혈액 냉장고 위변조 경보] {node_id} ({module}, 원인: {sensors})"
    text = (
        f"[위변조 경보 시작]\n"
        f"- 대상: {node_id}\n"
        f"- 탐지 모듈: {module}\n"
        f"- 의심 센서: {sensors}\n"
        f"- 보고 온도(T_rep): {t_rep_str}\n"
        f"- 복원 온도(T_est): {t_est_str}\n"
        f"- 추정 시작 시각: {onset_str}"
    )
    return subject, text


def send_telegram(bot_token: str, chat_id: str, text: str, timeout: float = 10.0) -> None:
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    data = urlencode({"chat_id": chat_id, "text": text}).encode("utf-8")
    req = Request(url, data=data, method="POST")
    with urlopen(req, timeout=timeout):
        pass


def send_email(cfg: DashboardConfig, subject: str, text: str, timeout: float = 10.0) -> None:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = cfg.alert_email_from
    msg["To"] = cfg.alert_email_to
    msg.set_content(text)
    with smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=timeout) as smtp:
        smtp.starttls()
        if cfg.smtp_user:
            smtp.login(cfg.smtp_user, cfg.smtp_password)
        smtp.send_message(msg)


def _load_alarm_state(path: str) -> dict[str, tuple[int, int]]:
    """디스크에 저장된 노드별 마지막 (boot, seq) 카운터를 불러온다."""
    if not path:
        return {}
    target = Path(path)
    if not target.exists():
        return {}
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return {}
        loaded: dict[str, tuple[int, int]] = {}
        for node_id, pair in raw.items():
            if (
                isinstance(node_id, str)
                and isinstance(pair, list)
                and len(pair) == 2
                and all(type(v) is int and 0 <= v < 2**63 for v in pair)
            ):
                loaded[node_id] = (pair[0], pair[1])
        return loaded
    except (OSError, ValueError, TypeError) as exc:
        print(f"[alarm][WARNING] 상태 파일 읽기 실패 ({target}): {exc}", flush=True)
        return {}


def _save_alarm_state(path: str, state: dict[str, tuple[int, int]]) -> None:
    """노드별 마지막 (boot, seq) 카운터를 원자적으로 디스크에 기록한다."""
    if not path:
        return
    target = Path(path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(f"{target.name}.tmp")
        serializable = {k: [v[0], v[1]] for k, v in state.items()}
        tmp.write_text(json.dumps(serializable, separators=(",", ":")), encoding="utf-8")
        os.replace(tmp, target)
    except OSError as exc:
        print(f"[alarm][WARNING] 상태 파일 저장 실패 ({target}): {exc}", flush=True)


class AlarmNotifier:
    """det/alarm start 이벤트를 검증한 뒤 설정된 채널(텔레그램/이메일)로 알린다."""

    def __init__(
        self,
        cfg: DashboardConfig,
        telegram_sender=send_telegram,
        email_sender=send_email,
    ):
        self.cfg = cfg
        self._telegram_sender = telegram_sender
        self._email_sender = email_sender
        self._last: dict[str, tuple[int, int]] = _load_alarm_state(self.cfg.alarm_state_path)
        if self.cfg.allow_unsigned_alarms:
            print(
                "[alarm][WARNING] NOTIFY_ALLOW_UNSIGNED=1 이 활성화되어 있습니다. "
                "서명 키가 없는 det/alarm 메시지도 허용됩니다 (시험 환경 전용).",
                flush=True,
            )

    def handle_mqtt(self, topic: str, payload: bytes, *, now_ms: int | None = None) -> str:
        verifiers = self.cfg.det_verifiers
        code, body = verify_alarm_envelope(
            topic,
            payload,
            verifiers,
            self._last,
            now_ms=now_ms,
            max_age_ms=self.cfg.alarm_max_age_ms,
            allow_unsigned=self.cfg.allow_unsigned_alarms,
            prefix=self.cfg.topic_prefix,
        )
        if code != "ok" or body is None:
            print(f"[alarm] 거부 ({code}): {topic}", flush=True)
            return code

        self._last[body["id"]] = (int(body["boot"]), int(body["seq"]))
        _save_alarm_state(self.cfg.alarm_state_path, self._last)

        if body["v"].get("event") != "start":
            return "ignored_non_start"

        subject, text = format_alarm_message(body)
        attempted = 0
        succeeded = 0
        if self.cfg.telegram_bot_token and self.cfg.telegram_chat_id:
            attempted += 1
            try:
                self._telegram_sender(self.cfg.telegram_bot_token, self.cfg.telegram_chat_id, text)
                succeeded += 1
            except Exception as exc:
                print(f"[alarm] 텔레그램 전송 실패: {type(exc).__name__}", flush=True)
        if self.cfg.smtp_host and self.cfg.alert_email_from and self.cfg.alert_email_to:
            attempted += 1
            try:
                self._email_sender(self.cfg, subject, text)
                succeeded += 1
            except Exception as exc:
                print(f"[alarm] 메일 전송 실패: {type(exc).__name__}", flush=True)
        if attempted == 0:
            print(f"[alarm] 전송 채널 미설정 (로그 출력):\n{text}", flush=True)
            return "logged"
        if succeeded == 0:
            return "send_failed"
        print(f"[alarm] 알림 전송 완료: {subject}", flush=True)
        return "sent"
