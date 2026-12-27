"""v1.7 봉투 검증. 호출자는 ok와 late 모두 마지막 카운터를 갱신한다."""
import hmac
import json
import time

FRESH_MS = 30_000
TELE_LIMIT_MS = 3_600_000
ALARM_LIMIT_MS = 86_400_000


def _invalid(value):
    raise ValueError(value)


def verify(topic, payload, keys, last, *, now_ms=None, clock="wall", evidence=None):
    """(판정, 통과한 body 또는 None)을 반환한다. last는 id별 (boot, seq) 사전이다."""
    if clock not in ("wall", "message"):
        raise ValueError(clock)
    try:
        envelope = json.loads(payload.decode("utf-8"))
        raw = envelope["body"]
        if not isinstance(raw, str):
            return "malformed", None
        body = json.loads(raw, parse_constant=_invalid)
        if not isinstance(body, dict):
            return "malformed", None
        if evidence is not None:
            # 서명 검증 전의 값이므로 감사 로그에만 사용한다.
            for field in ("boot", "seq", "ts"):
                value = body.get(field)
                if type(value) is int and 0 <= value < 2**63:
                    evidence[field] = value
            if isinstance(body.get("id"), str):
                evidence["id"] = body["id"].encode().decode()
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

    if node not in keys:
        return "unknown_node", None
    if topic.rpartition("/")[0] != "bft/v1/" + node:
        return "id_mismatch", None
    expected = hmac.digest(keys[node], data, "sha256").hex()
    if not tag.isascii() or not hmac.compare_digest(tag, expected):
        return "auth_fail", None
    if (body["boot"], body["seq"]) <= last.get(node, (-1, -1)):
        return "replay", None
    if clock == "wall":
        age = (time.time_ns() // 1_000_000 if now_ms is None else now_ms) - body["ts"]
        if topic.endswith("/det/alarm"):
            limit = ALARM_LIMIT_MS
        elif topic.endswith("/tele"):
            limit = TELE_LIMIT_MS
        else:
            limit = FRESH_MS
        if age > limit:
            return "stale", None
        if age < -5_000:
            return "future", None
        if age > FRESH_MS:
            return "late", body
    return "ok", body
