"""배치 처리: 하루치 이상을 한꺼번에 넣어 원신호를 계산한다. 임계값을 정하고 엔진을 검증할 때 쓴다.

simulation/detect.py의 raw_signals()와 같은 신호를 plant_models.py의 모델로 계산한다. 이전 형식의 아티팩트
(simulation/의 모델을 담은 것)는 원본 함수로 넘긴다."""
from __future__ import annotations

import numpy as np

from ._simlib import sim_config, sim_detect, sim_models

H = sim_config.WINDOW_H


def raw_signals(df, art):
    if not getattr(art["thermal"], "uses_next", False):
        return sim_detect.raw_signals(df, art)
    T, P, W, Ta = (df[c].to_numpy(float) for c in ("T_rep", "P_rep", "W", "Ta"))
    state = art["power"].predict(W)
    u, d, since = sim_models.state_features(state)
    X = np.column_stack([T, P]) - art["mu_TP"]
    Tv = art["virtual"].predict(P, u, d, since, Ta)
    Tv[:art["virtual"].CONTEXT] = np.nan      # 처음 몇 분은 지연값이 모자라 추정하지 않는다
    T_sim = art["thermal"].open_loop(T, Ta, u, d, since, H)
    Tv_sim = art["thermal"].open_loop(Tv, Ta, u, d, since, H)
    sig = {"z_T": T, "z_P": P, "maha": np.sqrt(np.einsum("ij,jk,ik->i", X, art["icov_TP"], X)), "cusum_T": T,
           "virtual": T - Tv, "virtual_pt": T - Tv, "thermal": T - T_sim, "thermal_P": Tv - Tv_sim}
    on, off = sim_detect.switch_points(state)
    for name, x in (("switch", T), ("switch_P", Tv)):
        sig[name] = np.full(len(T), np.nan)
        sig[name][on] = x[on - 1] - art["switch_T"][0]
        sig[name][off] = x[off - 1] - art["switch_T"][1]
    return sig, dict(state=state, u=u, d=d, since=since, T_virtual=Tv, T_sim=T_sim)
