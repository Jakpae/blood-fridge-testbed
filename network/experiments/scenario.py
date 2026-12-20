"""로컬 실험용 YAML 스키마. 명령어, 주소, 임의 경로는 받지 않는다."""
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import yaml


def fields(data, allowed):
    if not isinstance(data, dict) or data.keys() - set(allowed.split()):
        raise ValueError(f"허용하는 설정은 {allowed}입니다")


def number(data, name, default, low=1, high=None):
    value = data.get(name, default)
    if type(value) is not int or value < low or (high is not None and value > high):
        raise ValueError(f"{name} 범위 또는 정수 형식 오류")
    return value


@dataclass(frozen=True)
class Scenario:
    name: str
    fridges: tuple[str, ...]
    minutes: int
    seed: int
    start: str
    options: tuple[str, ...]
    measurements: tuple[str, ...]
    repeat: int
    timeout: int

    @classmethod
    def load(cls, path: Path):
        try:
            config = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            raise ValueError("시나리오 YAML 오류") from exc
        fields(config, "scenario_id emulator measurements repeat timeout injection")
        name = config.get("scenario_id")
        if not isinstance(name, str) or not re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9_-]*", name):
            raise ValueError("scenario_id 형식 오류")
        if config.get("injection") is not None:
            raise ValueError("외부 주입은 지원하지 않습니다")
        em = config.get("emulator")
        fields(em, "fridges minutes seed start speed attack")
        n = number(em, "fridges", 1, high=8)
        fridges = tuple(f"fr{i+1:02d}" for i in range(n))
        minutes = number(em, "minutes", None)
        number(em, "speed", 0, 0, 0)
        dt = datetime.fromisoformat(str(em.get("start", "2026-12-20T00:00:00Z")))
        if dt.tzinfo is None or dt.second or dt.microsecond:
            raise ValueError("시간대가 있는 분 경계 시각을 지정하세요")
        options = ()
        attack = em.get("attack")
        if attack is not None:
            fields(attack, "kind at fridge length")
            kind = attack.get("kind")
            fridge = attack.get("fridge", "fr01")
            if kind not in ("offset", "drift", "spike", "missing", "multi") or fridge not in fridges:
                raise ValueError("합성 센서 시나리오 또는 냉장고 번호 오류")
            at = number(attack, "at", None, high=minutes - 1)
            length = number(attack, "length", minutes - at, high=minutes - at)
            options = ("--attack", kind, "--at", str(at), "--attack-fridge", fridge,
                       "--attack-len", str(length))
        available = ["evaluate", "observe", "verdict"]
        metrics = config.get("measurements", available)
        if (not isinstance(metrics, list) or not metrics or any(m not in available for m in metrics)
                or len(set(metrics)) != len(metrics)):
            raise ValueError("measurements에는 evaluate, observe, verdict 중 하나 이상을 지정하세요")
        return cls(name, fridges, minutes, number(em, "seed", 2026, 0),
                   dt.astimezone(UTC).isoformat(), options, tuple(metrics),
                   number(config, "repeat", 1), number(config, "timeout", 180))
