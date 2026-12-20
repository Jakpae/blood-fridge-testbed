"""YAML 손상 시나리오 (tc netem).

예시:
    interface: bft0
    allow: [bft0]
    loss_pct: 5
    delay_ms: 200
    jitter_ms: 50

loss_pct는 0~100, delay_ms·jitter_ms는 0 이상이다. interface와 allow는 safety.guard_interface가 검사한다.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

ALLOWED = {"interface", "allow", "loss_pct", "delay_ms", "jitter_ms"}


@dataclass(frozen=True)
class NetemScenario:
    interface: str
    allow: tuple[str, ...]
    loss_pct: float = 0.0
    delay_ms: float = 0.0
    jitter_ms: float = 0.0
    extra: dict = field(default_factory=dict)

    @classmethod
    def load(cls, path: str | Path) -> "NetemScenario":
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("시나리오는 YAML 매핑이어야 한다")
        unknown = set(data) - ALLOWED
        if unknown:
            raise ValueError(f"알 수 없는 키: {sorted(unknown)}")
        return cls.from_dict(data)

    @classmethod
    def from_dict(cls, data: dict) -> "NetemScenario":
        interface = data.get("interface")
        if not isinstance(interface, str) or not interface:
            raise ValueError("interface(문자열)가 필요하다")
        allow = data.get("allow", [])
        if not isinstance(allow, list) or not all(isinstance(x, str) for x in allow):
            raise ValueError("allow는 문자열 목록이어야 한다")
        loss = _number(data, "loss_pct", 0.0, 0.0, 100.0)
        delay = _number(data, "delay_ms", 0.0, 0.0, 600_000.0)
        jitter = _number(data, "jitter_ms", 0.0, 0.0, 600_000.0)
        if jitter > 0 and delay == 0:
            raise ValueError("jitter_ms를 쓰려면 delay_ms가 0보다 커야 한다 (tc netem 제약)")
        return cls(interface, tuple(allow), loss, delay, jitter)


def _number(data: dict, name: str, default: float, low: float, high: float) -> float:
    value = data.get(name, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name}은 숫자여야 한다")
    if not low <= value <= high:
        raise ValueError(f"{name}은 {low}~{high} 범위여야 한다 (현재 {value})")
    return float(value)
