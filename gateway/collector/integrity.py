"""v1 봉투 검증. 호출자는 ok일 때만 마지막 카운터를 갱신한다."""
import hmac
import json
import time


def _invalid(value):
    raise ValueError(value)


def verify(topic, payload, keys, last, *, now_ms=None, clock="wall"):
    """(판정, 통과한 body 또는 None)을 반환한다. last는 id별 (boot, seq) 사전이다."""
    if clock not in ("wall", "message"):
        raise ValueError(clock)
    try:
        envelope = json.loads(payload.decode("utf-8"))
        raw, tag = envelope["body"], envelope["tag"]
        if not isinstance(raw, str) or not isinstance(tag, str):
            return "malformed", None
        body = json.loads(raw, parse_constant=_invalid)
        node = body["id"]
        if not isinstance(node, str) or not isinstance(body["v"], dict):
            return "malformed", None
        if any(type(body[k]) is not int or body[k] < 0 for k in ("boot", "seq", "ts")):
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
        if age > 30000:
            return "stale", None
        if age < -5000:
            return "future", None
    return "ok", body
