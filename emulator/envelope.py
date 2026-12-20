"""docs/interfaces.md 3장: 서명 봉투 {"body": <압축 JSON 문자열>, "tag": <HMAC-SHA256 hex>}."""
from __future__ import annotations

import hashlib
import hmac
import json
import math

TOPIC_PREFIX = "bft/v1"


def node_id(site: str, fridge: str, node: str) -> str:
    return f"{site}/{fridge}/{node}"


def topic(site: str, fridge: str, node: str, kind: str) -> str:
    return f"{TOPIC_PREFIX}/{site}/{fridge}/{node}/{kind}"


def clean_values(v: dict) -> dict:
    """결측(NaN, None)은 키를 뺀다 (interfaces.md 4장)."""
    out = {}
    for k, x in v.items():
        if x is None:
            continue
        if isinstance(x, float) and math.isnan(x):
            continue
        out[k] = x
    return out


def make_body(nid: str, boot: int, seq: int, ts_ms: int, values: dict) -> str:
    """values는 호출하는 쪽에서 clean_values()로 정리해서 넘긴다 (gt의 attack처럼 null이 의미 있는 키가 있다)."""
    return json.dumps({"id": nid, "boot": boot, "seq": seq, "ts": ts_ms, "v": values},
                      separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def sign_body(key: bytes, body: str) -> str:
    return hmac.new(key, body.encode("utf-8"), hashlib.sha256).hexdigest()


def seal(key: bytes, nid: str, boot: int, seq: int, ts_ms: int, values: dict) -> bytes:
    """MQTT 페이로드(UTF-8 바이트)를 만든다."""
    body = make_body(nid, boot, seq, ts_ms, values)
    return json.dumps({"body": body, "tag": sign_body(key, body)},
                      separators=(",", ":"), ensure_ascii=False).encode("utf-8")
