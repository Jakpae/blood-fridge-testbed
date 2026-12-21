"""공격 메시지 만들기 (docs/interfaces.md 3·6장).

각 공격은 게이트웨이 수집기의 verify()가 **거부**해야 하는 봉투를 만든다. 목적은 방어 검증이다.
수집기가 기대한 verdict로 막는지 확인한다. 공격자는 실제 HMAC 키를 모른다고 가정한다.
- 주입 계열(no_signature, forged_signature, unknown_node, id_spoof, no_tag, bad_json, non_ascii_tag):
  가짜 봉투를 새로 만든다.
- 재전송 계열(replay, boot_rewind, stale_replay): 선에서 **가로챈** 정상 봉투(bytes)를 그대로 다시 보낸다.
  서명된 본문은 키 없이 고칠 수 없으므로, 공격자가 할 수 있는 일은 과거 프레임을 다시 흘리는 것뿐이다.
- 시계 조작 계열(future_ts, past_stale): 공격자가 키를 갖는 것이 아니라, **정상 노드의 시계를 틀어지게 만든**
  경우(예: NTP 위조)를 모사한다. 노드 자신이 틀린 시각으로 서명하므로 서명은 맞고, 신선도 검사만 막는다.
  그래서 시험 환경의 노드 키가 필요하다 (`--keys-file`). 실제 운영 키에는 쓰지 않는다.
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
        Attack("no_tag", pwr_topic, _no_tag(_body(pwr, now_ms)),
               "malformed", "tag 필드를 지운 봉투"),
        Attack("bad_json", pwr_topic, b'{"body": "{\\"id\\":', "malformed", "JSON으로 읽을 수 없는 페이로드"),
        Attack("non_ascii_tag", pwr_topic, _envelope(_body(pwr, now_ms), key=None, tag="\u00e9" * 64),
               "auth_fail", "비ASCII 문자 태그 (검증 함수가 예외로 멈추지 않는지, #78)"),
    ]


def _no_tag(body_obj: dict) -> bytes:
    body = json.dumps(body_obj, separators=(",", ":"), ensure_ascii=False)
    return json.dumps({"body": body}, separators=(",", ":")).encode("utf-8")


SKEW_BOOT = 2**31 - 1     # 실제 노드보다 큰 boot라서 replay에 먼저 걸리지 않는다. 거부되면 카운터는 바뀌지 않는다.
FUTURE_SKEW_MS = 10_000   # 미래 허용 5 s를 넘는다
PAST_SKEW_MS = 3_600_001  # tele 저장 한도 3600 s를 넘는다


def clock_skew_attacks(nid: str, key: bytes, now_ms: int) -> list[Attack]:
    """시계가 틀어진 정상 노드(NTP 위조 등)를 모사한다. 서명은 맞고 신선도 검사로만 막힌다.

    key는 시험 환경의 노드 키다 (에뮬레이터 키 파일). 거부된 메시지는 게이트웨이의 (boot, seq)를
    갱신하지 않으므로, 큰 boot를 써도 실제 노드의 다음 메시지에 영향이 없다."""
    topic = f"{PREFIX}/{nid}/tele"
    values = {"W": 300.0, "Ta": 22.0} if nid.endswith("/pwr") else {"T": 4.0}
    return [
        Attack("future_ts", topic, _envelope(_body(nid, now_ms + FUTURE_SKEW_MS, boot=SKEW_BOOT, values=values), key=key),
               "future", f"노드 시계가 {FUTURE_SKEW_MS // 1000}초 앞선 경우 (허용 5초)"),
        Attack("past_stale", topic, _envelope(_body(nid, now_ms - PAST_SKEW_MS, boot=SKEW_BOOT, seq=1, values=values),
                                              key=key),
               "stale", "노드 시계가 1시간 넘게 뒤처진 경우 (tele 저장 한도 3600초)"),
    ]


def replay_attacks(captured: dict[str, bytes], now_ms: int) -> list[Attack]:
    """선에서 가로챈 정상 봉투를 다시 보내는 공격들.

    captured: 노드 ID → 가로챈 정상 tele 페이로드(bytes). 토픽은 그 ID에서 만든다.
    게이트웨이가 이미 그 (boot, seq)를 받았다고 가정하므로 재전송은 replay로 막힌다.
    """
    out = []
    for nid, payload in captured.items():
        topic = f"{PREFIX}/{nid}/tele"
        out.append(Attack("replay", topic, payload, "replay", "가로챈 정상 표본을 그대로 재전송"))
        out.append(Attack("boot_rewind", topic, payload, "replay",
                          "재부팅 후 과거 (boot, seq) 프레임을 재전송"))
    return out


def stale_replay_attack(nid: str, old_payload: bytes) -> Attack:
    """게이트웨이가 받지 못한(유실된) 프레임을 3600초 넘게 지나 재전송 → stale (interfaces.md 6장 6단계).

    이미 받은 프레임이면 순번 검사가 먼저라서 replay로 막힌다. 그래서 명령줄 도구는 이 공격을 보내지 않는다."""
    return Attack("stale_replay", f"{PREFIX}/{nid}/tele", old_payload, "stale",
                  "ts가 3600초를 초과한 프레임 재전송")
