"""det/alarm 서명 검증(docs/interfaces.md v1.1) 및 텔레그램·이메일(SMTP) 경보 알림."""
from datetime import datetime, timezone
from email.message import EmailMessage
import hmac
import importlib.util
import json
import os
from pathlib import Path
import smtplib
import threading
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .config import DashboardConfig

GATEWAY_INTEGRITY = (
    Path(__file__).resolve().parent.parent / "gateway" / "collector" / "integrity.py"
)
ALARM_FUTURE_MS = 5_000
DEFAULT_MAX_ACCEPT_AGE_MS = 86_400_000
MAX_QUEUE_ITEMS = 200
DELAYED_PREFIX = "[지연 전송] "
DELAYED_ENDED_NOTE = "이미 끝난 경보일 수 있으니 현재 상태를 확인하세요."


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
    max_age_ms: int = DEFAULT_MAX_ACCEPT_AGE_MS,
    allow_unsigned: bool = False,
    prefix: str = "bft/v1",
) -> tuple[str, dict | None]:
    """docs/interfaces.md v1.1 순서대로 det/alarm 봉투를 검증한다 (기본 fail-closed).

    - 1~5단계(malformed, unknown_node, id_mismatch, auth_fail, replay)는 gateway verify()를 따른다.
    - 6~7단계(신선도)는 max_age_ms(기본 24시간) 초과를 stale, +5초 초과를 future로 거부한다.
    - 5분(ALARM_MAX_AGE_MS) 초과 ~ max_age_ms 이하는 통과시키며 호출 측에서 [지연 전송]을 붙여 보낸다.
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
    """경보 제목과 본문 문자열을 생성한다 (power_lost v1.3, env_lost v1.5는 위변조 경보와 구별)."""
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

    if module == "power_lost":
        subject = f"[혈액 냉장고 전력 채널 두절 경보] {node_id} ({module})"
        text = (
            f"[전력 채널 두절 경보 시작]\n"
            f"- 대상: {node_id}\n"
            f"- 탐지 모듈: {module}\n"
            f"- 안내: 전력 채널(pwr) 연속 또는 간헐 결측으로 탐지 엔진의 판단 근거가 약해졌습니다.\n"
            f"- 보고 온도(T_rep): {t_rep_str}\n"
            f"- 복원 온도(T_est): {t_est_str}\n"
            f"- 최초 결측 구간 시각: {onset_str}"
        )
        return subject, text

    if module == "env_lost":
        subject = f"[혈액 냉장고 온도 채널 두절 경보] {node_id} ({module})"
        text = (
            f"[온도 채널 두절 경보 시작]\n"
            f"- 대상: {node_id}\n"
            f"- 탐지 모듈: {module}\n"
            f"- 안내: 온도 채널(env) 결측 또는 지연으로 표시 온도(T)를 쓰지 못합니다. 두절 중에는 위변조를 탐지하지 못함.\n"
            f"- 보고 온도(T_rep): {t_rep_str}\n"
            f"- 복원 온도(T_est): {t_est_str}\n"
            f"- 최초 결측 구간 시각: {onset_str}"
        )
        return subject, text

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


def _format_coalesced_summary(bucket: dict, window_s: float) -> tuple[str, str]:
    """같은 냉장고·같은 module의 반복 start 경보를 하나로 묶은 요약 알림을 생성한다."""
    count = bucket["count"]
    first_str = datetime.fromtimestamp(bucket["first_ms"] / 1000.0, tz=timezone.utc).strftime(
        "%Y-%m-%d %H:%M:%S UTC"
    )
    last_str = datetime.fromtimestamp(bucket["last_ms"] / 1000.0, tz=timezone.utc).strftime(
        "%Y-%m-%d %H:%M:%S UTC"
    )
    if bucket.get("has_delayed"):
        label = f"연결이 끊긴 동안 {count}회 발생"
        header = f"[지연 경보 묶음 요약: {label}]"
    else:
        window_label = f"{max(1, round(window_s / 60))}분" if window_s >= 60 else f"{window_s:g}초"
        label = f"{window_label} 안에 {count}회 발생"
        header = f"[반복 경보 묶음 요약: {label}]"
    subject = f"[{label}] {bucket['subject']}"
    text = (
        f"{header}\n"
        f"- 최초 발생: {first_str}\n"
        f"- 최근 발생: {last_str}\n\n"
        f"{bucket['text']}"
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


def _resolve_queue_path(cfg: DashboardConfig) -> str:
    if cfg.alarm_queue_path:
        return cfg.alarm_queue_path
    if cfg.alarm_state_path:
        return str(Path(cfg.alarm_state_path).with_name("alarm_retry_queue.json"))
    return ""


def _resolve_dropped_path(queue_path: str) -> str:
    if not queue_path:
        return ""
    target = Path(queue_path)
    return str(target.with_name(f"{target.stem}.dropped.json"))


def _load_dropped_counts(path: str) -> dict[str, int]:
    """디스크에 저장된 채널별 대기열 생략(초과 폐기) 건수를 불러온다."""
    if not path:
        return {}
    target = Path(path)
    if not target.exists():
        return {}
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return {}
        loaded: dict[str, int] = {}
        for ch, cnt in raw.items():
            if ch in ("telegram", "email") and type(cnt) is int and cnt > 0:
                loaded[ch] = cnt
        return loaded
    except (OSError, ValueError, TypeError) as exc:
        print(f"[alarm][WARNING] 생략 건수 파일 읽기 실패 ({target}): {type(exc).__name__}", flush=True)
        return {}


def _save_dropped_counts(path: str, counts: dict[str, int]) -> None:
    """채널별 대기열 생략 건수를 원자적으로 저장한다(모두 0이면 파일 정리)."""
    if not path:
        return
    target = Path(path)
    active = {ch: int(cnt) for ch, cnt in counts.items() if ch in ("telegram", "email") and cnt > 0}
    try:
        if not active:
            if target.exists():
                target.unlink()
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(f"{target.name}.tmp")
        tmp.write_text(json.dumps(active, separators=(",", ":")), encoding="utf-8")
        os.replace(tmp, target)
    except OSError as exc:
        print(f"[alarm][WARNING] 생략 건수 파일 저장 실패 ({target}): {type(exc).__name__}", flush=True)


def _trim_queue(
    queue: list[dict],
    *,
    in_flight: set[tuple[str, int, int, str, str]] | None = None,
    max_items: int | None = None,
) -> tuple[list[dict], list[dict]]:
    """대기열이 max_items를 넘으면 첫 경보와 전송 중(_in_flight) 항목을 남기고 정리한다.

    버리는 순서:
      1순위: 요약 항목 (kind == 'summary', 오래된 순)
      2순위: 냉장고·module·채널별 첫 경보를 제외한 중간 반복 경보 (오래된 순)
      3순위: 위 항목이 없을 때만 전송 중이 아닌 가장 오래된 항목
    """
    limit = MAX_QUEUE_ITEMS if max_items is None else max_items
    if len(queue) <= limit:
        return list(queue), []

    protected_keys = in_flight or set()
    working = list(enumerate(queue))
    dropped: list[dict] = []

    while len(working) > limit:
        # 각 (id, module, channel)에서 가장 이른 kind='alarm' 항목을 첫 경보로 보호한다.
        first_alarm_indices: set[int] = set()
        earliest_by_group: dict[tuple[str, str, str], tuple[tuple[int, int, int, int], int]] = {}
        for idx, item in working:
            if item.get("kind", "alarm") != "alarm":
                continue
            gkey = (item["id"], str(item.get("module", "unknown")), item["channel"])
            order = (item["created_ms"], item["boot"], item["seq"], idx)
            prev = earliest_by_group.get(gkey)
            if prev is None or order < prev[0]:
                earliest_by_group[gkey] = (order, idx)
        for _, idx in earliest_by_group.values():
            first_alarm_indices.add(idx)

        def _evict_priority(entry: tuple[int, dict]) -> tuple[int, int, int, int, int] | None:
            idx, item = entry
            if _item_key(item) in protected_keys:
                return None
            is_summary = item.get("kind", "alarm") == "summary"
            if is_summary:
                tier = 0
            elif idx not in first_alarm_indices:
                tier = 1
            else:
                tier = 2
            return (tier, item["created_ms"], item["boot"], item["seq"], idx)

        candidates = [(_evict_priority(e), pos) for pos, e in enumerate(working)]
        evictable = [(prio, pos) for prio, pos in candidates if prio is not None]
        if not evictable:
            # 남은 항목이 모두 전송 중이면 지금 버리지 않는다.
            break
        _, drop_pos = min(evictable, key=lambda pair: pair[0])
        _, dropped_item = working.pop(drop_pos)
        dropped.append(dropped_item)

    return [item for _, item in working], dropped


def _load_retry_queue(path: str, *, max_items: int | None = None) -> tuple[list[dict], dict[str, int]]:
    """디스크에 저장된 채널별 경보 재시도 대기열을 불러온다 (비밀정보 미포함)."""
    limit = MAX_QUEUE_ITEMS if max_items is None else max_items
    if not path:
        return [], {}
    target = Path(path)
    if not target.exists():
        return [], {}
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            return [], {}
        loaded: list[dict] = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            if item.get("channel") not in ("telegram", "email"):
                continue
            if not isinstance(item.get("id"), str) or not isinstance(item.get("subject"), str) or not isinstance(item.get("text"), str):
                continue
            if any(type(item.get(k)) is not int for k in ("boot", "seq", "attempts", "created_ms", "next_retry_ms")):
                continue
            loaded.append(item)
        kept, dropped = _trim_queue(loaded, max_items=limit)
        dropped_counts: dict[str, int] = {}
        for item in dropped:
            ch = item["channel"]
            dropped_counts[ch] = dropped_counts.get(ch, 0) + 1
            print(
                f"[alarm][WARNING] 재시도 대기열 한도({limit}) 초과로 로드 시 생략: "
                f"{item.get('kind', 'alarm')} {ch} {item['id']} "
                f"boot={item['boot']} seq={item['seq']}",
                flush=True,
            )
        return kept, dropped_counts
    except (OSError, ValueError, TypeError) as exc:
        print(f"[alarm][WARNING] 재시도 대기열 읽기 실패 ({target}): {type(exc).__name__}", flush=True)
        return [], {}


def _save_retry_queue(path: str, queue: list[dict]) -> None:
    """채널별 경보 재시도 대기열을 원자적으로 디스크에 기록한다."""
    if not path:
        return
    target = Path(path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(f"{target.name}.tmp")
        tmp.write_text(json.dumps(queue, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        os.replace(tmp, target)
    except OSError as exc:
        print(f"[alarm][WARNING] 재시도 대기열 저장 실패 ({target}): {type(exc).__name__}", flush=True)


def _format_delayed_message(subject: str, text: str, age_ms: int) -> tuple[str, str]:
    """오래된 경보(alarm_max_age_ms 초과 ~ 24시간 이하)에 [지연 전송] 표시를 한 번만 붙인다."""
    delay_min = max(1, age_ms // 60_000)
    delayed_subject = subject if subject.startswith(DELAYED_PREFIX) else f"{DELAYED_PREFIX}{subject}"
    if text.startswith(DELAYED_PREFIX):
        delayed_text = text
    else:
        delayed_text = (
            f"{DELAYED_PREFIX}원본 시각 대비 약 {delay_min}분 지연 전송\n"
            f"{DELAYED_ENDED_NOTE}\n"
            f"{text}"
        )
    return delayed_subject, delayed_text


def _item_key(item: dict) -> tuple[str, int, int, str, str]:
    return (item["id"], item["boot"], item["seq"], item["channel"], item.get("kind", "alarm"))


class AlarmNotifier:
    """det/alarm start 이벤트를 검증한 뒤 설정된 채널(텔레그램/이메일)로 알린다.

    전송에 실패한 채널은 디스크 대기열(JSON)에 저장하고 지수 백오프로 재시도한다.
    """

    def __init__(
        self,
        cfg: DashboardConfig,
        telegram_sender=send_telegram,
        email_sender=send_email,
    ):
        self.cfg = cfg
        self._telegram_sender = telegram_sender
        self._email_sender = email_sender
        self._lock = threading.Lock()
        self._in_flight: set[tuple[str, int, int, str, str]] = set()
        self._drop_notice_in_flight: set[str] = set()
        self._drop_notice_backoff: dict[str, tuple[int, int]] = {}
        self._last: dict[str, tuple[int, int]] = _load_alarm_state(self.cfg.alarm_state_path)
        self._queue_path: str = _resolve_queue_path(self.cfg)
        self._dropped_path: str = _resolve_dropped_path(self._queue_path)
        self._dropped: dict[str, int] = _load_dropped_counts(self._dropped_path)
        self._queue, load_dropped = _load_retry_queue(self._queue_path, max_items=MAX_QUEUE_ITEMS)
        if load_dropped:
            for ch, cnt in load_dropped.items():
                self._dropped[ch] = self._dropped.get(ch, 0) + cnt
            _save_dropped_counts(self._dropped_path, self._dropped)
            _save_retry_queue(self._queue_path, self._queue)
        self._coalesce: dict[tuple[str, str, bool], dict] = {}
        if self.cfg.allow_unsigned_alarms:
            print(
                "[alarm][WARNING] NOTIFY_ALLOW_UNSIGNED=1 이 활성화되어 있습니다. "
                "서명 키가 없는 det/alarm 메시지도 허용됩니다 (시험 환경 전용).",
                flush=True,
            )

    def _channel_configured(self, channel: str) -> bool:
        if channel == "telegram":
            return bool(self.cfg.telegram_bot_token and self.cfg.telegram_chat_id)
        if channel == "email":
            return bool(self.cfg.smtp_host and self.cfg.alert_email_from and self.cfg.alert_email_to)
        return False

    def _send_channel(self, channel: str, subject: str, text: str) -> bool:
        label = "텔레그램" if channel == "telegram" else "메일"
        try:
            if channel == "telegram":
                self._telegram_sender(self.cfg.telegram_bot_token, self.cfg.telegram_chat_id, text)
            else:
                self._email_sender(self.cfg, subject, text)
            return True
        except Exception as exc:
            # 봇 토큰·URL 등이 로그에 남지 않도록 예외 종류만 출력한다.
            print(f"[alarm] {label} 전송 실패: {type(exc).__name__}", flush=True)
            return False

    def _backoff_ms(self, attempts: int) -> int:
        base = max(0.1, float(self.cfg.alarm_retry_base_s))
        cap = max(base, float(self.cfg.alarm_retry_max_s))
        exponent = max(0, attempts - 1)
        delay_s = min(base * (2**exponent), cap)
        return int(delay_s * 1000)

    def _apply_queue_trim_unlocked(self) -> None:
        kept, dropped = _trim_queue(
            self._queue,
            in_flight=self._in_flight,
            max_items=MAX_QUEUE_ITEMS,
        )
        if not dropped:
            return
        self._queue = kept
        for item in dropped:
            ch = item["channel"]
            self._dropped[ch] = self._dropped.get(ch, 0) + 1
            print(
                f"[alarm][WARNING] 재시도 대기열 한도({MAX_QUEUE_ITEMS}) 초과로 생략: "
                f"{item.get('kind', 'alarm')} {ch} {item['id']} "
                f"boot={item['boot']} seq={item['seq']}",
                flush=True,
            )
        _save_dropped_counts(self._dropped_path, self._dropped)

    def _enqueue_failure_unlocked(
        self,
        *,
        body: dict,
        channel: str,
        subject: str,
        text: str,
        now_ms: int,
        attempts: int = 1,
        next_retry_ms: int | None = None,
        kind: str = "alarm",
        trim: bool = True,
    ) -> tuple[str, int, int, str, str]:
        key = (str(body["id"]), int(body["boot"]), int(body["seq"]), channel, kind)
        if any(_item_key(existing) == key for existing in self._queue):
            return key
        created_ms = int(body.get("ts", now_ms))
        module = str(body.get("v", {}).get("module", "unknown"))
        item = {
            "id": key[0],
            "boot": key[1],
            "seq": key[2],
            "ts": created_ms,
            "channel": channel,
            "kind": kind,
            "module": module,
            "subject": subject,
            "text": text,
            "attempts": attempts,
            "created_ms": created_ms,
            "next_retry_ms": now_ms + self._backoff_ms(attempts) if next_retry_ms is None else next_retry_ms,
        }
        self._queue.append(item)
        if trim:
            self._apply_queue_trim_unlocked()
        return key

    def _upsert_summary_unlocked(
        self,
        *,
        bucket: dict,
        channels: list[str],
    ) -> None:
        """반복 start 요약 알림을 디스크 대기열(kind=summary)에 넣거나 갱신한다.

        created_ms를 창 끝 시각으로 두어 정상 창 종료 발송 시 [지연 전송]으로 오표기되지 않게 한다.
        """
        sum_subject, sum_text = _format_coalesced_summary(bucket, self.cfg.alarm_coalesce_s)
        if bucket.get("has_delayed"):
            sum_subject, sum_text = _format_delayed_message(
                sum_subject,
                sum_text,
                int(bucket.get("max_delay_ms", 0)),
            )
        due_ms = bucket["window_end_ms"]
        module = bucket.get("module", "unknown")
        added = False
        for ch in channels:
            key = (bucket["id"], bucket["boot"], bucket["seq"], ch, "summary")
            existing = next((it for it in self._queue if _item_key(it) == key), None)
            if existing is not None:
                existing["subject"] = sum_subject
                existing["text"] = sum_text
                existing["module"] = module
                existing["created_ms"] = due_ms
                existing["next_retry_ms"] = due_ms
                existing["attempts"] = 0
                continue
            item = {
                "id": key[0],
                "boot": key[1],
                "seq": key[2],
                "ts": due_ms,
                "channel": ch,
                "kind": "summary",
                "module": module,
                "subject": sum_subject,
                "text": sum_text,
                "attempts": 0,
                "created_ms": due_ms,
                "next_retry_ms": due_ms,
            }
            self._queue.append(item)
            added = True
        if added:
            self._apply_queue_trim_unlocked()

    def pending_retries(self) -> int:
        with self._lock:
            return len(self._queue)

    def handle_mqtt(self, topic: str, payload: bytes, *, now_ms: int | None = None) -> str:
        now = time.time_ns() // 1_000_000 if now_ms is None else now_ms
        verifiers = self.cfg.det_verifiers
        channels = [ch for ch in ("telegram", "email") if self._channel_configured(ch)]
        subject = ""
        text = ""
        alarm_age_ms = 0
        is_delayed = False
        channel_keys: dict[str, tuple[str, int, int, str, str]] = {}

        with self._lock:
            max_accept_age_ms = int(self.cfg.alarm_queue_max_age_s * 1000)
            code, body = verify_alarm_envelope(
                topic,
                payload,
                verifiers,
                self._last,
                now_ms=now,
                max_age_ms=max_accept_age_ms,
                allow_unsigned=self.cfg.allow_unsigned_alarms,
                prefix=self.cfg.topic_prefix,
            )
            if code != "ok" or body is None:
                print(f"[alarm] 거부 ({code}): {topic}", flush=True)
                return code

            if body["v"].get("event") != "start":
                self._last[body["id"]] = (int(body["boot"]), int(body["seq"]))
                _save_alarm_state(self.cfg.alarm_state_path, self._last)
                return "ignored_non_start"

            subject, text = format_alarm_message(body)
            event_ts = int(body["ts"])
            alarm_age_ms = now - event_ts
            is_delayed = alarm_age_ms > self.cfg.alarm_max_age_ms
            if not channels:
                self._last[body["id"]] = (int(body["boot"]), int(body["seq"]))
                _save_alarm_state(self.cfg.alarm_state_path, self._last)
                log_text = (
                    _format_delayed_message(subject, text, alarm_age_ms)[1]
                    if is_delayed
                    else text
                )
                print(f"[alarm] 전송 채널 미설정 (로그 출력):\n{log_text}", flush=True)
                return "logged"

            coalesce_ms = int(max(0.0, self.cfg.alarm_coalesce_s) * 1000)
            if coalesce_ms > 0:
                # 지연 경보와 실시간 경보의 묶음 창을 분리해 옛 경보가 새 경보를 늦추거나 요약을 오염시키지 않게 한다.
                group_key = (str(body["id"]), str(body["v"].get("module", "unknown")), is_delayed)
                bucket = self._coalesce.get(group_key)
                # < (미만) 판정으로 창 끝 정각에 온 start는 새 창으로 시작해 요약 중복 발송을 막는다.
                if bucket is not None and now - bucket["window_start_ms"] < coalesce_ms:
                    bucket["count"] += 1
                    bucket["first_ms"] = min(bucket["first_ms"], event_ts)
                    bucket["last_ms"] = max(bucket["last_ms"], event_ts)
                    bucket["subject"] = subject
                    bucket["text"] = text
                    if is_delayed:
                        bucket["has_delayed"] = True
                        bucket["max_delay_ms"] = max(bucket["max_delay_ms"], alarm_age_ms)
                    # _last 저장 전에 요약 항목을 디스크 대기열에 먼저 기록·갱신한다.
                    self._upsert_summary_unlocked(bucket=bucket, channels=channels)
                    _save_retry_queue(self._queue_path, self._queue)
                    self._last[body["id"]] = (int(body["boot"]), int(body["seq"]))
                    _save_alarm_state(self.cfg.alarm_state_path, self._last)
                    return "coalesced"
                self._coalesce[group_key] = {
                    "window_start_ms": now,
                    "window_end_ms": now + coalesce_ms,
                    "first_ms": event_ts,
                    "last_ms": event_ts,
                    "count": 1,
                    "id": str(body["id"]),
                    "boot": int(body["boot"]),
                    "seq": int(body["seq"]),
                    "module": str(body["v"].get("module", "unknown")),
                    "subject": subject,
                    "text": text,
                    "has_delayed": is_delayed,
                    "max_delay_ms": alarm_age_ms if is_delayed else 0,
                }

            # (a) Write-ahead: 전송 전에 새 항목 키를 먼저 _in_flight에 등록하고 대기열에 기록(next_retry_ms = now)한다.
            # 전송에 성공하면 바로 제거되므로 대기열 정리는 finally에서 수행해 생략 오계산과 첫 경보 축출을 막는다.
            for ch in channels:
                key = (str(body["id"]), int(body["boot"]), int(body["seq"]), ch, "alarm")
                channel_keys[ch] = key
                self._in_flight.add(key)
                self._enqueue_failure_unlocked(
                    body=body,
                    channel=ch,
                    subject=subject,
                    text=text,
                    now_ms=now,
                    attempts=0,
                    next_retry_ms=now,
                    trim=False,
                )
            _save_retry_queue(self._queue_path, self._queue)

            # (b) 대기열 저장이 끝난 뒤에만 재전송 방지 카운터(_last)를 저장한다.
            self._last[body["id"]] = (int(body["boot"]), int(body["seq"]))
            _save_alarm_state(self.cfg.alarm_state_path, self._last)

        send_subject, send_text = (
            _format_delayed_message(subject, text, alarm_age_ms)
            if is_delayed
            else (subject, text)
        )
        # 잠금 밖에서 채널별 전송 수행 (예외가 나도 finally에서 _in_flight를 해제한다)
        succeeded = 0
        outcomes: dict[tuple[str, int, int, str, str], bool] = {}
        try:
            for ch in channels:
                ok = self._send_channel(ch, send_subject, send_text)
                outcomes[channel_keys[ch]] = ok
                if ok:
                    succeeded += 1
        finally:
            with self._lock:
                if outcomes:
                    next_queue: list[dict] = []
                    for item in self._queue:
                        key = _item_key(item)
                        if key not in outcomes:
                            next_queue.append(item)
                            continue
                        if not outcomes[key]:
                            updated = dict(item)
                            new_attempts = max(1, item["attempts"] + 1)
                            updated["attempts"] = new_attempts
                            updated["next_retry_ms"] = now + self._backoff_ms(new_attempts)
                            next_queue.append(updated)
                    self._queue = next_queue
                for key in channel_keys.values():
                    self._in_flight.discard(key)
                self._apply_queue_trim_unlocked()
                _save_retry_queue(self._queue_path, self._queue)

        if succeeded == 0:
            return "send_failed"
        print(f"[alarm] 알림 전송 완료: {send_subject}", flush=True)
        return "sent"

    def process_retry_queue(self, *, now_ms: int | None = None) -> dict[str, int]:
        """재시도 시각이 도래한 채널별 경보·묶음 요약을 전송한다. 만료(기본 24시간 초과)는 폐기한다."""
        now = time.time_ns() // 1_000_000 if now_ms is None else now_ms
        max_queue_age_ms = int(self.cfg.alarm_queue_max_age_s * 1000)
        stats = {"sent": 0, "retried": 0, "dropped": 0}
        due_items: list[dict] = []
        due_keys: list[tuple[str, int, int, str, str]] = []

        with self._lock:
            changed = False
            kept: list[dict] = []
            for item in self._queue:
                key = _item_key(item)
                age_ms = now - item["created_ms"]
                if age_ms > max_queue_age_ms:
                    print(
                        f"[alarm][WARNING] 만료 경보 폐기 ({int(age_ms // 1000)}초 경과): "
                        f"{item['channel']} {item['id']} boot={item['boot']} seq={item['seq']}",
                        flush=True,
                    )
                    stats["dropped"] += 1
                    changed = True
                    continue
                if not self._channel_configured(item["channel"]):
                    print(
                        f"[alarm][WARNING] 미설정 채널 재시도 항목 폐기: "
                        f"{item['channel']} {item['id']} boot={item['boot']} seq={item['seq']}",
                        flush=True,
                    )
                    stats["dropped"] += 1
                    changed = True
                    continue
                kept.append(item)
                if item["next_retry_ms"] <= now and key not in self._in_flight:
                    self._in_flight.add(key)
                    due_items.append(dict(item))
                    due_keys.append(key)
            if changed:
                self._queue = kept
                _save_retry_queue(self._queue_path, self._queue)

        outcomes: list[tuple[tuple[str, int, int, str, str], bool]] = []
        if due_items:
            try:
                for item in due_items:
                    key = _item_key(item)
                    age_ms = now - item["created_ms"]
                    subject = item["subject"]
                    text = item["text"]
                    if age_ms > self.cfg.alarm_max_age_ms:
                        subject, text = _format_delayed_message(subject, text, age_ms)
                    ok = self._send_channel(item["channel"], subject, text)
                    outcomes.append((key, ok))
            finally:
                with self._lock:
                    by_key = {key: ok for key, ok in outcomes}
                    if by_key:
                        next_queue: list[dict] = []
                        changed = False
                        for item in self._queue:
                            key = _item_key(item)
                            if key not in by_key:
                                next_queue.append(item)
                                continue
                            changed = True
                            if by_key[key]:
                                stats["sent"] += 1
                                print(
                                    f"[alarm] 재시도 알림 전송 완료 ({item['channel']}): "
                                    f"{item['id']} boot={item['boot']} seq={item['seq']}",
                                    flush=True,
                                )
                            else:
                                new_attempts = max(1, item["attempts"] + 1)
                                updated = dict(item)
                                updated["attempts"] = new_attempts
                                updated["next_retry_ms"] = now + self._backoff_ms(new_attempts)
                                next_queue.append(updated)
                                stats["retried"] += 1
                        if changed:
                            self._queue = next_queue
                            _save_retry_queue(self._queue_path, self._queue)
                    for key in due_keys:
                        self._in_flight.discard(key)

        # 복구 시 대기열 초과로 생략된 건수를 채널별로 한 번 알린다 (실패 시 _backoff_ms로 간격 증가).
        recovered_channels = {key[3] for key, ok in outcomes if ok}
        drop_notices: list[tuple[str, int]] = []
        with self._lock:
            pending_channels = {item["channel"] for item in self._queue}
            for ch, cnt in list(self._dropped.items()):
                if cnt <= 0 or ch in self._drop_notice_in_flight:
                    continue
                if not self._channel_configured(ch):
                    continue
                backoff = self._drop_notice_backoff.get(ch)
                if backoff is not None and now < backoff[1]:
                    continue
                if ch in recovered_channels or ch not in pending_channels:
                    self._drop_notice_in_flight.add(ch)
                    drop_notices.append((ch, cnt))

        for ch, cnt in drop_notices:
            ok = False
            try:
                subj = f"[혈액 냉장고 경보 알림 복구] 장애 중 {cnt}건 생략"
                txt = (
                    f"[경보 대기열 생략 안내]\n"
                    f"- 채널: {ch}\n"
                    f"- 장애 중 대기열 한도({MAX_QUEUE_ITEMS}건) 초과로 생략된 경보: {cnt}건\n"
                    f"- 냉장고·모듈별 첫 경보는 우선 유지되었습니다."
                )
                ok = self._send_channel(ch, subj, txt)
            finally:
                with self._lock:
                    self._drop_notice_in_flight.discard(ch)
                    if ok:
                        remaining = self._dropped.get(ch, 0) - cnt
                        if remaining > 0:
                            self._dropped[ch] = remaining
                        else:
                            self._dropped.pop(ch, None)
                        self._drop_notice_backoff.pop(ch, None)
                        _save_dropped_counts(self._dropped_path, self._dropped)
                    else:
                        prev_attempts = self._drop_notice_backoff.get(ch, (0, 0))[0]
                        new_attempts = prev_attempts + 1
                        self._drop_notice_backoff[ch] = (
                            new_attempts,
                            now + self._backoff_ms(new_attempts),
                        )

        return stats
