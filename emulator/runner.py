"""가상 냉장고 재생기: 1분 단위 시나리오를 10초마다 규약대로 발행한다.

- 한 분(minute) 안의 10초 메시지 6개는 기본(intra="hold")으로 그 분의 시뮬레이션 값을 그대로 쓴다.
  그래서 탐지기가 UTC 1분 단위로 평균을 내면 simulation/의 1분 값과 같아진다(반올림 오차만 남는다).
- intra="interp"는 한 분 안에서 값이 변하게 한다. T, P, Ta는 이웃한 분 값 사이를 10초 단위로 선형 보간하고
  (W는 운전 상태가 분 단위 계단이라 보간하지 않는다),
  noise > 0이면 센서 잡음(SENSOR_SIGMA × noise)을 더한다. 둘 다 **분 평균은 그대로** 두도록 보정한다.
  6개를 모두 받으면 탐지 입력이 hold와 같고, 일부를 잃으면 분 평균이 달라진다 (손실 실험용, #68 리뷰).
  보간은 공격 경계를 넘지 않는다. 위조되지 않은 분의 표본은 공격이 없을 때와 같다 (#100).
- ts는 10초 평균 구간의 **시작 시각**이다. 그래야 각 메시지가 자기 분(minute) 구간에 들어간다.
- V, I, PF, Wh는 simulation/에 없는 값이라 W에서 만든 합성값이다 (탐지에는 W만 쓴다).
"""
from __future__ import annotations

import json
import sys
import time
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ._simlib import tsat_r134a
from .envelope import clean_values, node_id, seal, topic
from .keys import KeyStore
from .state import BootCounter

FW_VERSION = "emu-0.1.0"
TELE_PERIOD_S = 10
TICKS_PER_MIN = 60 // TELE_PERIOD_S
NODES = ("pwr", "env", "gt")
INTRA_MODES = ("hold", "interp")
# 10초 표본의 센서 잡음 표준편차 (noise=1일 때). 실물 값이 아니라 손실 실험용 가정값이다.
SENSOR_SIGMA = {"T": 0.05, "P": 0.005, "W": 2.0, "Ta": 0.05}   # °C, bar, W, °C


def intra_minute(x: np.ndarray, rng: np.random.Generator | None = None, sigma: float = 0.0,
                 interp: bool = True) -> np.ndarray:
    """1분 값 x(길이 n) → 10초 표본 (n, 6). 각 행의 평균은 x와 같다 (NaN인 분은 NaN).

    interp=True: 분 중심(i + 0.5)을 잇는 선형 보간을 10초 구간 중심에서 읽고, 행 평균을 x에 맞춘다.
    interp=False: 분 값을 그대로 쓴다 (전력처럼 운전 상태가 분 단위 계단인 값).
    sigma > 0이면 행 평균이 0인 잡음을 더한다."""
    n = len(x)
    ok = ~np.isnan(x)
    out = np.full((n, TICKS_PER_MIN), np.nan)
    if not ok.any():
        return out
    centers = np.arange(n) + 0.5
    ticks = (np.arange(n)[:, None] + (np.arange(TICKS_PER_MIN) + 0.5) / TICKS_PER_MIN).ravel()
    if interp:
        y = np.interp(ticks, centers[ok], x[ok]).reshape(n, TICKS_PER_MIN)
    else:
        y = np.repeat(np.where(ok, x, 0.0)[:, None], TICKS_PER_MIN, axis=1)
    if rng is not None and sigma > 0:
        y = y + rng.normal(0.0, sigma, y.shape)
    y = y - y.mean(axis=1, keepdims=True) + x[:, None]
    y[~ok] = np.nan
    return y


def intra_minute_attacked(x: np.ndarray, base: np.ndarray, attacked: np.ndarray,
                          rng: np.random.Generator | None = None, sigma: float = 0.0) -> np.ndarray:
    """공격 경계를 넘지 않는 intra_minute().

    전체를 한 번에 보간하면 공격 시작 직전 분의 뒤쪽 표본에 위조값이 섞인다 (#100).
    - 공격 없는 분: base(공격이 없을 때의 값)로 보간한다. 같은 시드의 정상 재생과 표본까지 같다.
    - 공격 받은 분: 이어진 공격 구간 안에서만 x를 보간한다.
    잡음은 공격 여부와 관계없이 같은 순서로 뽑으므로 정상 재생과 같다."""
    out = intra_minute(base)
    edges = np.flatnonzero(np.diff(np.r_[0, attacked.astype(int), 0]))
    for s, e in zip(edges[::2], edges[1::2]):
        out[s:e] = intra_minute(x[s:e])
    if rng is not None and sigma > 0:
        noise = rng.normal(0.0, sigma, out.shape)
        out = out + noise - noise.mean(axis=1, keepdims=True)
    return out


@dataclass
class Outgoing:
    topic: str
    payload: bytes
    qos: int = 1
    retain: bool = False


@dataclass
class NodeState:
    nid: str
    key: bytes
    boot: int
    seq: int = 0

    def seal(self, ts_ms: int, values: dict) -> bytes:
        payload = seal(self.key, self.nid, self.boot, self.seq, ts_ms, values)
        self.seq += 1
        return payload


@dataclass
class VirtualFridge:
    site: str
    fridge: str
    df: pd.DataFrame           # build_scenario() 결과
    keys: KeyStore
    boots: BootCounter
    publish_gt: bool = True
    seed: int = 0
    intra: str = "hold"        # "hold": 분 값 그대로 6번, "interp": 분 안에서 변화 (분 평균 유지)
    noise: float = 0.0         # intra="interp"일 때 센서 잡음 배율 (SENSOR_SIGMA × noise)
    nodes: dict = field(default_factory=dict)

    def __post_init__(self):
        names = NODES if self.publish_gt else NODES[:2]
        for n in names:
            nid = node_id(self.site, self.fridge, n)
            self.nodes[n] = NodeState(nid, self.keys.get(nid), self.boots.next(nid))
        self._wh = 0.0
        self._rng = np.random.default_rng(self.seed + 99)
        # 열 단위 배열로 미리 꺼내 둔다 (매 틱 DataFrame 접근을 피함)
        d = self.df
        self._T_rep = d["T_rep"].to_numpy(float)
        self._P_rep = d["P_rep"].to_numpy(float)
        self._W = d["W"].to_numpy(float)
        self._Ta = d["Ta"].to_numpy(float)
        self._u = d["u"].to_numpy(int)
        self._d = d["d"].to_numpy(int)
        self._T_true = d["T_true"].to_numpy(float)
        self._door = d["door"].to_numpy(float)
        self._attack = d["attack"].to_numpy(object)
        if self.intra not in INTRA_MODES:
            raise ValueError(f"intra는 {INTRA_MODES} 중 하나여야 한다")
        if self.noise < 0 or (self.noise > 0 and self.intra == "hold"):
            raise ValueError("noise는 0 이상이고 intra='interp'에서만 쓴다")
        self._ticks = None
        if self.intra == "interp":
            rng = np.random.default_rng(self.seed + 7)
            # 전력은 시뮬레이션에서 운전 상태(분 단위 계단)로 정해지므로 보간하지 않고 잡음만 더한다.
            # 계단 사이를 보간하면 대기 쪽 분에서 음수가 나와 분 평균이 깨진다.
            # 위조 대상인 T, P는 공격 경계를 넘어 보간하지 않는다. 난수를 뽑는 순서는 T, P, W, Ta로 고정한다.
            sig = {k: s * self.noise for k, s in SENSOR_SIGMA.items()}
            attacked = d["label"].to_numpy() > 0
            self._ticks = {
                "T": intra_minute_attacked(self._T_rep, d["T_base"].to_numpy(float), attacked, rng, sig["T"]),
                "P": intra_minute_attacked(self._P_rep, d["P_base"].to_numpy(float), attacked, rng, sig["P"]),
                "W": intra_minute(self._W, rng, sig["W"], interp=False),
                "Ta": intra_minute(self._Ta, rng, sig["Ta"]),
            }

    def _value(self, k: str, i: int, j: int) -> float:
        """i번째 분, j번째 10초 틱의 값."""
        if self._ticks is not None:
            return self._ticks[k][i, j]
        return {"T": self._T_rep, "P": self._P_rep, "W": self._W, "Ta": self._Ta}[k][i]

    @property
    def n_ticks(self) -> int:
        return len(self.df) * TICKS_PER_MIN

    def status_topic(self, n: str) -> str:
        return topic(self.site, self.fridge, n, "status")

    def status_payload(self, online: bool, speed: float) -> bytes:
        msg = {"online": online}
        if online:
            msg.update({"fw": FW_VERSION, "sync": True, "speed": speed})
        return json.dumps(msg, separators=(",", ":")).encode()

    def _electrical(self, i: int, j: int = 0) -> dict:
        W = self._value("W", i, j)
        if W < 0:          # interp 잡음으로 대기 전력 근처에서 음수가 나오면 0으로 자른다 (분 평균이 아주 조금 달라짐)
            W = 0.0
        if self._d[i]:
            pf = 0.98          # 제상 히터(저항 부하)
        elif self._u[i]:
            pf = 0.85          # 컴프레서(유도 부하)
        else:
            pf = 0.60          # 대기(팬·제어기)
        V = 220.0 + self._rng.normal(0, 0.8)
        self._wh += W * TELE_PERIOD_S / 3600.0
        return {"W": round(float(W), 1), "V": round(float(V), 1), "I": round(float(W / (V * pf)), 3),
                "PF": pf, "Wh": round(self._wh, 1), "Ta": round(float(self._value("Ta", i, j)), 2)}

    def tick(self, k: int, ts_ms: int) -> list[Outgoing]:
        """k번째 10초 틱의 메시지들."""
        i, j = divmod(k, TICKS_PER_MIN)
        out = []
        pwr = self.nodes["pwr"]
        out.append(Outgoing(topic(self.site, self.fridge, "pwr", "tele"), pwr.seal(ts_ms, self._electrical(i, j))))

        P, T = self._value("P", i, j), self._value("T", i, j)
        env_v = clean_values({
            "T": round(float(T), 2) if not np.isnan(T) else None,
            "Te": round(float(tsat_r134a(P)), 2) if not np.isnan(P) else None,
            "P": round(float(P) * 100.0, 1) if not np.isnan(P) else None,   # bar → kPa
        })
        env = self.nodes["env"]
        out.append(Outgoing(topic(self.site, self.fridge, "env", "tele"), env.seal(ts_ms, env_v)))

        if "gt" in self.nodes:
            gt_v = {"T_true": round(float(self._T_true[i]), 2), "door": int(self._door[i] > 0),
                    "attack": self._attack[i]}
            out.append(Outgoing(topic(self.site, self.fridge, "gt", "tele"), self.nodes["gt"].seal(ts_ms, gt_v)))
        return out


class Clock:
    """시뮬레이션 시각 → 벽시계 대기. speed=0이면 기다리지 않는다.

    wall=True(실시간 재생)면 실행 시작 시각이 아니라 실제 UTC 시각에 맞춘다. 표본의 ts(구간 시작)가
    벽시계와 같아야 게이트웨이의 stale/future 검사를 통과하기 때문이다. 이미 late_s초 넘게 지난 표본은
    늦게 보내지 않고 건너뛴다 (wait_until이 False). 실물 센서도 늦게 켜지면 그 구간은 비어 있다.
    """

    def __init__(self, t0_ms: int, speed: float, sleep=time.sleep, now=time.monotonic,
                 wall: bool = False, epoch=time.time, late_s: float = 5.0):
        self.t0_ms, self.speed = t0_ms, speed
        self._sleep, self._now = sleep, now
        self._wall0 = now()
        self.wall, self._epoch, self.late_s = wall, epoch, late_s
        self.skipped = 0

    def wait_until(self, sim_ms: int) -> bool:
        if self.wall:
            dt = sim_ms / 1000.0 - self._epoch()
            if dt < -self.late_s:
                self.skipped += 1
                return False
            if dt > 0:
                self._sleep(dt)
            return True
        if self.speed <= 0:
            return True
        target = self._wall0 + (sim_ms - self.t0_ms) / 1000.0 / self.speed
        dt = target - self._now()
        if dt > 0:
            self._sleep(dt)
        return True


def run(fridges: list[VirtualFridge], publisher, t0_ms: int, speed: float, log=sys.stderr,
        clock: Clock | None = None) -> int:
    """모든 냉장고를 같은 시계로 재생한다. 보낸 메시지 수를 돌려준다."""
    clock = clock or Clock(t0_ms, speed)
    for f in fridges:
        for n in f.nodes:
            publisher.publish(Outgoing(f.status_topic(n), f.status_payload(True, speed), retain=True))
    n_ticks = min(f.n_ticks for f in fridges)
    sent = 0
    try:
        for k in range(n_ticks):
            ts_ms = t0_ms + k * TELE_PERIOD_S * 1000
            if not clock.wait_until(ts_ms):
                continue
            for f in fridges:
                for msg in f.tick(k, ts_ms):
                    publisher.publish(msg)
                    sent += 1
            if speed <= 0 and k % TICKS_PER_MIN == TICKS_PER_MIN - 1 and hasattr(publisher, "sync"):
                # 최대 속도: 시뮬레이션 1분마다 브로커 수신 확인을 기다린다. 노드별 연결이 서로 몇 분씩
                # 앞서 나가지 않게 하고(수신 측 1분 집계), 브로커 대기열이 넘치지 않게 한다.
                publisher.sync()
            if log and k % (TICKS_PER_MIN * 60) == 0:
                minute = k // TICKS_PER_MIN
                print(f"[emulator] {minute // 60:>4d}시간째, 보낸 메시지 {sent}", file=log, flush=True)
    finally:
        for f in fridges:
            for n in f.nodes:
                publisher.publish(Outgoing(f.status_topic(n), f.status_payload(False, speed), retain=True))
        publisher.flush()
    return sent
