"""1분 단위 시나리오 생성: simulation/sim.py로 운전을 만들고, attacks.py와 같은 방식으로 공격을 주입한다.

simulation/attacks.py의 make_episode()는 공격 시작 시각과 길이를 난수로 정한다.
에뮬레이터는 사용자가 시각을 정해야 하므로, 같은 변조 수식을 시작 시각을 인자로 받는 형태로 옮겼다.
수식은 attacks.py와 한 줄씩 대응하며, tests/test_scenario.py가 make_episode()와 결과가 같음을 확인한다.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from ._simlib import ATTACKS, DAY, PLANT, psat_r134a, simulate, tsat_r134a

REPLAY_KINDS = ("defrost_replay", "compoff_replay")


@dataclass(frozen=True)
class AttackSpec:
    kind: str
    start: int                 # 공격 시작 [분, 시나리오 처음부터]
    length: int | None = None  # 공격 길이 [분]. None이면 시나리오 끝까지 (missing은 기본 60분)

    def end(self, n_min: int) -> int:
        if self.length is None:
            return n_min if self.kind != "missing" else min(n_min, self.start + 60)
        return min(n_min, self.start + self.length)


def build_scenario(n_min: int, seed: int, plant=PLANT, start_min: int = 0,
                   attack: AttackSpec | None = None, rng: np.random.Generator | None = None) -> pd.DataFrame:
    """n_min분짜리 시나리오를 만든다.

    반환 열: sim.simulate()의 열(minute, T_true, T_rep, P_rep[bar], W, Ta, u, d, door)
            + attack(공격 이름 또는 None, 공격 구간에만) + label(위조된 지점 1)
            + T_base, P_base[bar](공격이 전혀 없을 때의 보고값. runner의 분 안 보간이 공격 전 표본에
              공격 이후 값을 섞지 않게 하는 기준이다, #100)
    rng: 변조에 쓰는 난수(spike, defrost_freeze). None이면 seed로 만든다.
    """
    if attack is not None:
        if attack.kind not in ATTACKS:
            raise ValueError(f"알 수 없는 공격: {attack.kind} (가능: {', '.join(ATTACKS)})")
        if not 0 < attack.start < n_min:
            raise ValueError(f"공격 시작({attack.start}분)은 0보다 크고 시나리오 길이({n_min}분)보다 작아야 한다")
        if attack.kind in REPLAY_KINDS and attack.start < DAY:
            raise ValueError(f"{attack.kind}는 '어제 기록'을 틀어 주므로 공격 시작이 {DAY}분 이상이어야 한다")
    if rng is None:
        rng = np.random.default_rng(seed + 7)

    force = None
    if attack is not None:
        actuation = ATTACKS[attack.kind][1]
        if actuation:
            # sim.simulate의 force는 끝을 받지 않으므로 공격은 시작 이후 끝까지 실제 설비 조작이 이어진다.
            force = {"start": attack.start, "mode": actuation}
    df = simulate(n_min, seed, force=force, start_min=start_min, p=plant)
    df["label"] = 0
    df["attack"] = None
    # 설비 조작(force)은 df 자체를 바꾸므로 조작 없는 운전을 따로 만든다. 공격 시작 전까지는 두 결과가 같다.
    base = df if force is None else simulate(n_min, seed, start_min=start_min, p=plant)
    df["T_base"], df["P_base"] = base["T_rep"].to_numpy().copy(), base["P_rep"].to_numpy().copy()
    if attack is None:
        return df

    start = attack.start
    end = attack.end(n_min)
    if force is not None:
        end = n_min  # 설비 조작은 되돌리지 않으므로 공격 구간도 끝까지
    idx = slice(start, end)
    m = end - start
    T = df["T_rep"].to_numpy().copy()
    P = df["P_rep"].to_numpy().copy()
    k = np.arange(m)
    kind = attack.kind

    # ---- 아래 수식은 simulation/attacks.py make_episode()와 같다 ----
    if kind == "offset":
        T[idx] -= 1.5
        df.loc[start:end - 1, "label"] = 1
    elif kind == "spike":
        hit = start + np.flatnonzero(rng.random(m) < 0.03)
        T[hit] += rng.choice([-4.0, 4.0], hit.size)
        df.loc[hit, "label"] = 1
    elif kind == "drift":
        T[idx] -= 0.01 * k
        df.loc[start:end - 1, "label"] = 1
    elif kind == "multi":
        T[idx] -= 1.5
        P[idx] = psat_r134a(tsat_r134a(P[idx]) - 1.5)
        df.loc[start:end - 1, "label"] = 1
    elif kind == "defrost_freeze":
        T[idx] = T[start - 1] + rng.normal(0, 0.05, m)
        P[idx] = P[start - 1] + rng.normal(0, 0.02, m)
        df.loc[start:end - 1, "label"] = 1
    elif kind in REPLAY_KINDS:
        T_orig = df["T_rep"].to_numpy()
        P_orig = df["P_rep"].to_numpy()
        T[idx] = T_orig[start - DAY:end - DAY]
        P[idx] = P_orig[start - DAY:end - DAY]
        df.loc[start:end - 1, "label"] = 1
    elif kind == "missing":
        T[idx] = np.nan
        df.loc[start:end - 1, "label"] = 1
    # ---------------------------------------------------------------

    df["T_rep"], df["P_rep"] = T, P
    df.loc[start:end - 1, "attack"] = kind
    return df
