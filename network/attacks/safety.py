"""대상 주소 안전장치 (AGENTS.md 2-6).

network/__main__.py의 target()과 같은 규칙이다. localhost와 격리망 10.42.0.0/24만 허용하고,
그 밖의 주소와 호스트 이름은 MQTT 클라이언트를 만들기 전에 거부한다. 공격 도구가 실수로
외부 브로커에 붙는 것을 막기 위해 연결 경로의 맨 앞에 둔다.
"""
from __future__ import annotations

import ipaddress

ALLOWED_NET = ipaddress.IPv4Network("10.42.0.0/24")


def guard_target(host: str) -> str:
    """허용된 대상이면 접속에 쓸 IPv4 문자열을 돌려주고, 아니면 ValueError를 낸다.

    DNS 조회는 하지 않는다. localhost는 127.0.0.1로 고정하고, 그 밖에는 IPv4 리터럴만 받는다.
    호스트 이름(예: broker.example.com)은 숫자 주소가 아니므로 여기서 거부된다.
    """
    if host == "localhost":
        return "127.0.0.1"
    try:
        ip = ipaddress.IPv4Address(host)
    except ipaddress.AddressValueError as exc:
        raise ValueError(f"대상은 IPv4 리터럴이어야 한다 (호스트 이름 불가): {host!r}") from exc
    if ip != ipaddress.IPv4Address("127.0.0.1") and ip not in ALLOWED_NET:
        raise ValueError(f"격리망({ALLOWED_NET}) 또는 localhost 외의 대상은 허용하지 않는다: {host}")
    return str(ip)
