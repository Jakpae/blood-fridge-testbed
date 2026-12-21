"""10초 메시지 → UTC 1분 구간 평균 (docs/interfaces.md 5장).

- 메시지의 ts(10초 구간 시작 시각)로 분 구간을 정한다.
- 구간은 분이 끝났고 두 노드 모두 그 분의 표본을 더 보낼 수 없으면 바로 닫는다. 수신 검증이 (boot, seq)가 커지는
  메시지만 받으므로, 그 분의 마지막 표본(:50)이나 그 뒤 표본이 온 노드에서는 그 분의 표본이 더 올 수 없다.
- 그렇지 않으면 grace(기본 90초)까지 기다렸다가 닫는다 (규약 v1.5, #154). 시각의 기준은 '워터마크'다. 벽시계, 또는
  message 시계에서는 노드별 최신 ts 중 가장 늦은 값이다 (DetectorService.watermark).
- 데이터가 하나도 없는 분도 빈 구간으로 내보낸다. 엔진은 연속된 분을 가정하기 때문이다.
- 이미 닫힌 구간에 늦게 도착한 메시지는 버리고 개수만 센다 (late).
"""
from __future__ import annotations

import math
from collections import defaultdict

from ._simlib import sim_core

MIN_MS = 60_000
TELE_MS = 10_000     # tele 한 건이 맡는 구간 (규약 5장)
GRACE_MS = 90_000    # 표본이 덜 온 분을 기다리는 최대 시간 (규약 v1.5)


def env_pressure_bar(v: dict) -> float | None:
    """env/tele 값에서 simulation 단위(bar)의 압력을 얻는다.
    P(kPa)가 있으면 그대로 쓰고, 없으면 증발기 온도 Te를 R-134a 포화압력으로 바꾼다
    (simulation의 가상 센서가 tsat_r134a(P) = 증발 온도를 입력으로 쓰므로 Te를 직접 쓰는 것과 같다)."""
    if v.get("P") is not None:
        return float(v["P"]) / 100.0
    if v.get("Te") is not None:
        return float(sim_core.psat_r134a(float(v["Te"])))
    return None


def fill_pressure_from_te(df):
    """1분 표(DataFrame)의 P(bar)가 빈 행을 Te로 채운다. P 열이 없으면 만든다 (calibrate, replay)."""
    import pandas as pd

    if "Te" not in df:
        return df
    te = pd.to_numeric(df["Te"], errors="coerce").to_numpy(float)
    te_p = pd.Series(sim_core.psat_r134a(te), index=df.index)
    df["P"] = pd.to_numeric(df["P"], errors="coerce").fillna(te_p) if "P" in df else te_p
    return df


class MinuteBinner:
    FIELDS = ("T", "P", "W", "Ta")
    NODES = ("pwr", "env")

    def __init__(self, grace_ms: int = 15_000):   # 실시간 서비스는 GRACE_MS를 준다. 기본값은 실험 도구(live_loss)의 이전 동작
        self.grace_ms = grace_ms
        self.bins: dict[int, dict[str, list]] = defaultdict(lambda: defaultdict(list))
        self.next_min: int | None = None   # 다음에 닫을 분 (epoch 분)
        self.late = 0
        self.newest: dict[str, int] = {}   # 노드별로 받은 가장 큰 ts

    def add(self, node: str, ts_ms: int, v: dict):
        m = ts_ms // MIN_MS
        self.newest[node] = max(self.newest.get(node, ts_ms), ts_ms)
        if self.next_min is not None and m < self.next_min:
            self.late += 1
            return
        if self.next_min is None:
            self.next_min = m
        b = self.bins[m]
        if node == "pwr":
            for k in ("W", "Ta"):
                if v.get(k) is not None:
                    b[k].append(float(v[k]))
        elif node == "env":
            if v.get("T") is not None:
                b["T"].append(float(v["T"]))
            p = env_pressure_bar(v)
            if p is not None:
                b["P"].append(p)

    def _complete(self, m: int) -> bool:
        """두 노드 모두 이 분의 표본을 더 보낼 수 없는지."""
        last_slot = (m + 1) * MIN_MS - TELE_MS
        return all(self.newest.get(n, -1) >= last_slot for n in self.NODES)

    def close(self, watermark_ms: int) -> list[tuple[int, dict]]:
        """닫을 수 있는 분 구간을 (bin_ts, {T, P, W, Ta}) 목록으로 돌려준다. 값이 없으면 None."""
        if self.next_min is None:
            return []
        upto = (watermark_ms - self.grace_ms) // MIN_MS   # 이 분 '전'까지 닫는다
        ended = watermark_ms // MIN_MS                    # 이 분 '전'까지는 끝난 분이다
        out = []
        while self.next_min < upto or (self.next_min < ended and self._complete(self.next_min)):
            b = self.bins.pop(self.next_min, {})
            vals = {k: (sum(b[k]) / len(b[k]) if b.get(k) else None) for k in self.FIELDS}
            out.append((self.next_min * MIN_MS, vals))
            self.next_min += 1
        return out

    def flush(self) -> list[tuple[int, dict]]:
        """데이터가 들어온 마지막 분까지 모두 닫는다 (종료할 때, 메시지가 끊겼을 때)."""
        if not self.bins:
            return []
        return self.close((max(self.bins) + 1) * MIN_MS + self.grace_ms)

    @property
    def pending(self) -> bool:
        return bool(self.bins)


def is_nan(x) -> bool:
    return x is None or (isinstance(x, float) and math.isnan(x))
