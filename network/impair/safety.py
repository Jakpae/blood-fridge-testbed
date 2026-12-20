"""인터페이스 안전장치 (AGENTS.md 2-6).

tc netem은 커널 라우팅에 직접 영향을 주므로, 격리망 전용 인터페이스에만 적용한다.
두 가지를 모두 통과해야 한다.
1. 인터페이스 이름이 시나리오의 명시적 허용 목록(allow)에 있어야 한다. 비면 거부한다.
2. 기본 경로(인터넷)를 지는 인터페이스가 아니어야 한다. `ip route`로 확인하며,
   확인이 불가능하면(도구 없음 등) 이름 기반 검사만 적용한다.

이름에는 공백·셸 특수문자를 허용하지 않는다. tc 명령에 인자로만 넘기지만, 설정 파일에서 들어온
값이므로 한 번 더 막는다.
"""
from __future__ import annotations

import re
import subprocess

# 물리·기본 인터페이스에서 흔히 쓰는 이름. 허용 목록에 넣어도 거부한다 (실수 방지).
PHYSICAL = re.compile(r"^(eth\d|en[ospx]|wl|ww|eno|enp|ens|wlp|wlan)\w*$")
NAME = re.compile(r"^[A-Za-z0-9._@-]{1,64}$")


def default_route_iface(run=subprocess.run) -> str | None:
    """기본 경로를 지는 인터페이스 이름. 확인할 수 없으면(도구 없음 등) None."""
    try:
        out = run(["ip", "-o", "route", "show", "default"], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    parts = out.stdout.split()
    if "dev" in parts:
        return parts[parts.index("dev") + 1]
    return None


def guard_interface(name: str, allow: list[str], *, run=subprocess.run) -> str:
    """허용된 인터페이스면 이름을 그대로 돌려주고, 아니면 ValueError를 낸다."""
    if not NAME.fullmatch(name):
        raise ValueError(f"인터페이스 이름에 허용되지 않은 문자가 있다: {name!r}")
    if not allow:
        raise ValueError("허용 목록(allow)이 비어 있다. 적용할 인터페이스를 명시해야 한다")
    if name not in allow:
        raise ValueError(f"{name}은 허용 목록에 없다 (허용: {allow})")
    if PHYSICAL.fullmatch(name):
        raise ValueError(f"{name}은 물리·기본 인터페이스 이름이라 거부한다. 격리망 전용 가상 인터페이스를 쓴다")
    if name == default_route_iface(run=run):
        raise ValueError(f"{name}은 기본 경로(인터넷) 인터페이스라 거부한다")
    return name
