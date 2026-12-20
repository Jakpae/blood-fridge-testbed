"""공격 메시지 만들기 (docs/interfaces.md 3·6장).

각 공격은 게이트웨이 수집기의 verify()가 **거부**해야 하는 봉투를 만든다. 목적은 방어 검증이다.
수집기가 기대한 verdict로 막는지 확인한다. 공격자는 실제 HMAC 키를 모른다고 가정한다.
- 주입 계열(no_signature, forged_signature, unknown_node, id_spoof): 가짜 봉투를 새로 만든다.
- 재전송 계열(replay, boot_rewind, stale_replay): 선에서 **가로챈** 정상 봉투(bytes)를 그대로 다시 보낸다.
  서명된 본문은 키 없이 고칠 수 없으므로, 공격자가 할 수 있는 일은 과거 프레임을 다시 흘리는 것뿐이다.
"""
from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass

PREFIX = "bft/v1"


@dataclass(frozen=True)
class Attack:
    name: str
    topic: str
    payload: bytes
    expected: str          # 기대 verdict (docs/interfaces.md 6장)
    note: str


def _envelope(body_obj: dict, *, key: bytes | None, tag: str | None = None) -> bytes:
    body = json.dumps(body_obj, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    if tag is None:
        tag = hmac.new(key, body.encode("utf-8"), hashlib.sha256).hexdigest()
    return json.dumps({"body": body, "tag": tag}, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _body(nid: str, ts_ms: int, *, boot: int = 1, seq: int = 0, values: dict | None = None) -> dict:
    return {"id": nid, "boot": boot, "seq": seq, "ts": ts_ms, "v": values or {"T": 4.0}}


def injection_attacks(site: str, fridge: str, now_ms: int) -> list[Attack]:
    """키를 모르는 공격자가 새로 만들어 주입하는 봉투들."""
    pwr = f"{site}/{fridge}/pwr"
    env = f"{site}/{fridge}/env"
    pwr_topic = f"{PREFIX}/{pwr}/tele"
    env_topic = f"{PREFIX}/{env}/tele"
    bogus = b"\x00" * 32            # 공격자가 지어낸 키. 실제 노드 키가 아니다.
    return [
        Attack("no_signature", pwr_topic, _envelope(_body(pwr, now_ms), key=None, tag=""),
               "auth_fail", "서명 자리를 빈 문자열로 둔 봉투"),
        Attack("forged_signature", pwr_topic, _envelope(_body(pwr, now_ms), key=bogus),
               "auth_fail", "가짜 키로 서명한 봉투"),
        Attack("unknown_node", f"{PREFIX}/{site}/{fridge}/rogue/tele",
               _envelope(_body(f"{site}/{fridge}/rogue", now_ms), key=bogus),
               "unknown_node", "키 목록에 없는 노드 ID"),
        Attack("id_spoof", env_topic, _envelope(_body(pwr, now_ms), key=bogus),
               "id_mismatch", "pwr 본문을 env 토픽으로 발행 (ID·토픽 불일치)"),
    ]


def replay_attacks(captured: dict[str, bytes], now_ms: int) -> list[Attack]:
    """선에서 가로챈 정상 봉투를 다시 보내는 공격들.

    captured: 노드 ID → 가로챈 정상 tele 페이로드(bytes). 토픽은 그 ID에서 만든다.
    게이트웨이가 이미 그 (boot, seq)를 받았다고 가정하므로 재전송은 replay로 막힌다.
    stale_replay는 ts가 오래된(>3600초) 프레임을 가정한다.
    """
    out = []
    for nid, payload in captured.items():
        topic = f"{PREFIX}/{nid}/tele"
        out.append(Attack("replay", topic, payload, "replay", "가로챈 정상 표본을 그대로 재전송"))
        out.append(Attack("boot_rewind", topic, payload, "replay",
                          "재부팅 후 과거 (boot, seq) 프레임을 재전송"))
    return out


def stale_replay_attack(nid: str, old_payload: bytes) -> Attack:
    """ts가 3600초 넘게 지난 프레임을 재전송 → stale. 신선도 경계(interfaces.md 6장 6단계) 시험."""
    return Attack("stale_replay", f"{PREFIX}/{nid}/tele", old_payload, "stale",
                  "ts가 3600초를 초과한 프레임 재전송")
