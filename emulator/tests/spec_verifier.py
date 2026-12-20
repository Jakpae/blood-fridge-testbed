"""docs/interfaces.md 6장 수신 검증을 문서 그대로 옮긴 참조 구현 (테스트 전용).

게이트웨이의 실제 구현(#5, gateway/collector/integrity.py)과는 별개로, 에뮬레이터 출력이
규약을 지키는지 독립적으로 확인하기 위해 둔다.
"""
import hashlib
import hmac
import json

STALE_MS = 30_000
FUTURE_MS = 5_000


class SpecVerifier:
    def __init__(self, keys: dict[str, bytes]):
        self.keys = keys
        self.last: dict[str, tuple[int, int]] = {}

    def check(self, topic: str, payload: bytes, now_ms: int | None):
        try:
            env = json.loads(payload)
            body_s, tag = env["body"], env["tag"]
            body = json.loads(body_s)
            nid, boot, seq, ts = body["id"], body["boot"], body["seq"], body["ts"]
            if not isinstance(body["v"], dict):
                return "malformed"
        except (ValueError, KeyError, TypeError):
            return "malformed"
        if nid not in self.keys:
            return "unknown_node"
        parts = topic.split("/")
        if "/".join(parts[2:5]) != nid:
            return "id_mismatch"
        good = hmac.new(self.keys[nid], body_s.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(good, tag):
            return "auth_fail"
        if nid in self.last and (boot, seq) <= self.last[nid]:
            return "replay"
        if now_ms is not None:
            if now_ms - ts > STALE_MS:
                return "stale"
            if ts - now_ms > FUTURE_MS:
                return "future"
        self.last[nid] = (boot, seq)
        return "ok"
