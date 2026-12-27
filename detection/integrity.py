"""수신 검증 (docs/interfaces.md 6장).

이슈 #5에 따라 게이트웨이의 `gateway/collector/integrity.py`의 verify()를 그대로 쓴다.
그 파일이 아직 없으면(게이트웨이 PR이 merge되기 전) 같은 시그니처의 대체 구현을 쓴다.

    verify(topic, payload, keys, last, *, now_ms=None, clock="wall") -> (code, body | None)
    호출하는 쪽이 code가 "ok" 또는 "late"일 때 last[id] = (boot, seq)를 갱신한다 (v1.2).
    "late"는 30 s~3600 s 늦게 도착한 tele로, 수용한다. 자기 1분 구간이 닫히기 전에 왔으면 실시간 모델에도 넣는다 (v1.5).
    det/alarm은 30 s~24시간이 "late"다. 탐지기는 det/*를 받지 않으므로 수집기에만 해당한다 (v1.7).
"""
from __future__ import annotations

import hashlib
import hmac
import importlib.util
import json
import time
from pathlib import Path

ACCEPTED = ("ok", "late")      # 수용 판정 (v1.2). 그 밖의 코드는 거부
TELE_MAX_AGE_MS = 3_600_000    # tele 저장 한도 = 펌웨어 보관 한도 (firmware/common/history.h)
ALARM_MAX_AGE_MS = 86_400_000  # det/alarm 저장 한도 (v1.7, 대시보드 알림 한도와 같음)
FRESH_MS = 30_000              # 실시간 신선도 한도 (tele와 det/alarm은 넘으면 late, det/est는 stale)
FUTURE_MS = 5_000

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
    # compare_digest는 비ASCII 문자열에서 TypeError를 낸다. 게이트웨이 구현과 같게 auth_fail로 거부한다
    if not tag.isascii() or not hmac.compare_digest(good, tag):
        return "auth_fail", None
    if (body["boot"], body["seq"]) <= last.get(nid, (-1, -1)):
        return "replay", None
    if clock == "wall":
        now = time.time_ns() // 1_000_000 if now_ms is None else now_ms
        age = now - body["ts"]
        limit = (TELE_MAX_AGE_MS if topic.endswith("/tele") else
                 ALARM_MAX_AGE_MS if topic.endswith("/det/alarm") else FRESH_MS)
        if age > limit:
            return "stale", None
        if -age > FUTURE_MS:
            return "future", None
        if age > FRESH_MS:
            return "late", body
    return "ok", body


def _load():
    if GATEWAY_INTEGRITY.exists():
        spec = importlib.util.spec_from_file_location("bft_gateway_integrity", GATEWAY_INTEGRITY)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.verify, "gateway"
    return _fallback_verify, "fallback"


verify, SOURCE = _load()
