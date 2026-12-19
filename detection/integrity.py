"""수신 검증 (docs/interfaces.md 6장).

이슈 #5에 따라 게이트웨이의 `gateway/collector/integrity.py`의 verify()를 그대로 쓴다.
그 파일이 아직 없으면(게이트웨이 PR이 merge되기 전) 같은 시그니처의 대체 구현을 쓴다.

    verify(topic, payload, keys, last, *, now_ms=None, clock="wall") -> (code, body | None)
    호출하는 쪽이 code == "ok"일 때 last[id] = (boot, seq)를 갱신한다.
"""
from __future__ import annotations

import hashlib
import hmac
import importlib.util
import json
import time
from pathlib import Path

GATEWAY_INTEGRITY = Path(__file__).resolve().parent.parent / "gateway" / "collector" / "integrity.py"


def _fallback_verify(topic, payload, keys, last, *, now_ms=None, clock="wall"):
    try:
        env = json.loads(payload.decode("utf-8") if isinstance(payload, (bytes, bytearray)) else payload)
        raw, tag = env["body"], env["tag"]
        if not isinstance(raw, str) or not isinstance(tag, str):
            return "malformed", None
        body = json.loads(raw)
        nid = body["id"]
        if not isinstance(nid, str) or not isinstance(body["v"], dict):
            return "malformed", None
        if any(type(body[k]) is not int or body[k] < 0 for k in ("boot", "seq", "ts")):
            return "malformed", None
    except (KeyError, TypeError, ValueError):
        return "malformed", None
    if nid not in keys:
        return "unknown_node", None
    if topic.rpartition("/")[0] != "bft/v1/" + nid:
        return "id_mismatch", None
    good = hmac.new(keys[nid], raw.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(good, tag):
        return "auth_fail", None
    if (body["boot"], body["seq"]) <= last.get(nid, (-1, -1)):
        return "replay", None
    if clock == "wall":
        now = time.time_ns() // 1_000_000 if now_ms is None else now_ms
        if now - body["ts"] > 30_000:
            return "stale", None
        if body["ts"] - now > 5_000:
            return "future", None
    return "ok", body


def _load():
    if GATEWAY_INTEGRITY.exists():
        spec = importlib.util.spec_from_file_location("bft_gateway_integrity", GATEWAY_INTEGRITY)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.verify, "gateway"
    return _fallback_verify, "fallback"


verify, SOURCE = _load()
