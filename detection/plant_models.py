"""탐지기가 쓰는 냉장고 모델. simulation/models.py의 ThermalModel과 VirtualTemp를 옮겨 와 두 가지를 고쳤다 (#173).

1. 열모델: i분 → i+1분의 온도 변화를 두 분의 운전 상태로 설명한다.
   원본은 i분의 상태만 썼다. 다음 분에 컴프레서가 꺼지면 온도는 이미 오르는데 모델은 '아직 냉각 중'으로 배운다.
   냉각이 끝날 무렵에 이런 표본이 몰려, 보정층이 "냉각이 6분을 넘으면 덜 식는다"고 잘못 익혔다. 그래서 냉각이 길게
   이어지는 제상 직후에 예측이 빗나갔다. 실물의 1분 평균은 앞뒤 두 분의 상태가 섞이므로 두 분을 모두 쓴다.
2. 가상 온도 센서: 주변 온도를 입력에 더하고, 압력 → 온도의 큰 흐름은 선형식으로 먼저 맞춘다.
   원본은 상태가 이어진 시간으로 온도를 짐작해서, 춥거나 더운 날과 표본이 적은 제상 구간에서 한쪽으로 치우쳤다.

원본 위치: simulation/models.py (수정하지 않는다)
"""
from __future__ import annotations

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import HuberRegressor, Ridge

from ._simlib import sim_models


def following(x):
    """한 분 뒤의 값. 마지막 분은 자기 값을 쓴다."""
    x = np.asarray(x)
    return np.concatenate([x[1:], x[-1:]])


class PlantThermal(sim_models.ThermalModel):
    """T[i+1] = T[i] + a(Ta-T) - b0*u[i] - b1*u[i+1] + h0*d[i] + h1*d[i+1] + 보정(g)"""

    uses_next = True

    @staticmethod
    def _X(T, Ta, now, nxt):
        return np.column_stack([Ta - T, -now[0], -nxt[0], now[1], nxt[1]])

    @staticmethod
    def _G(T, Ta, now, nxt):
        return np.column_stack([nxt[0], nxt[1], nxt[2], now[0], now[1], now[2], Ta, Ta - T])

    @staticmethod
    def _state(u, d):
        return (u > 0).astype(int) + 2 * (d > 0).astype(int)

    def fit(self, T, Ta, u, d, since):
        T, Ta = np.asarray(T, float), np.asarray(Ta, float)
        now, nxt = [x[:-1] for x in (u, d, since)], [x[1:] for x in (u, d, since)]
        dT, X = T[1:] - T[:-1], self._X(T[:-1], Ta[:-1], now, nxt)
        self.coef = HuberRegressor(fit_intercept=False, epsilon=1.35, alpha=0.0, max_iter=500).fit(X, dT).coef_
        self.a, self.b, self.h, self.c = self.coef[0], self.coef[1] + self.coef[2], self.coef[3] + self.coef[4], 0.0
        resid = dT - X @ self.coef
        self.extra_heat = float(max(np.mean(resid), 0.0))
        gap = Ta[:-1] - T[:-1]
        self.dom = (float(np.quantile(gap, 0.005)), float(np.quantile(gap, 0.995)))
        st = self._state(nxt[0], nxt[1])
        self.since_max = {k: float(nxt[2][st == k].max()) if (st == k).any() else 0.0 for k in (0, 1, 2)}
        self.g = None
        if self.use_correction:
            self.g = HistGradientBoostingRegressor(loss="absolute_error", max_iter=200, learning_rate=0.05,
                                                   random_state=0).fit(self._G(T[:-1], Ta[:-1], now, nxt), resid)
        return self

    def step(self, T, Ta, u, d, since, nxt=None):
        """nxt: 다음 분의 (u, d, since). 없으면 지금 상태가 이어진다고 본다."""
        now = (u, d, since)
        if nxt is None:
            nxt = (u, d, since + 1)
        out = T + self._X(T, Ta, now, nxt) @ self.coef
        if self.g is not None:
            # 학습 때 본 적 없는 온도 차이나 상태 지속 시간에서는 보정을 끄고 물리층만 쓴다 (원본과 같다)
            gap = Ta - T
            smax = np.choose(self._state(nxt[0], nxt[1]), [self.since_max[k] for k in (0, 1, 2)])
            inside = (gap >= self.dom[0]) & (gap <= self.dom[1]) & (nxt[2] <= smax)
            out = out + np.where(inside, self.g.predict(self._G(T, Ta, now, nxt)), 0.0)
        return out

    def open_loop(self, T, Ta, u, d, since, H):
        n = len(T)
        out = np.full(n, np.nan)
        if n <= H:
            return out
        sim = np.array(T[:n - H], float)
        for k in range(H):
            i = np.flatnonzero(~np.isnan(sim))
            j = i + k
            sim[i] = self.step(sim[i], Ta[j], u[j], d[j], since[j], (u[j + 1], d[j + 1], since[j + 1]))
        out[H:] = sim
        return out

    def rollout(self, T0, Ta, u, d, since, extra=0.0):
        out, T = np.empty(len(Ta)), np.array([T0], float)
        nx = [following(x) for x in (u, d, since)]
        for i in range(len(Ta)):
            out[i] = T[0]
            s = slice(i, i + 1)
            T = self.step(T, Ta[s], u[s], d[s], since[s], tuple(x[s] for x in nx)) + extra
        return out

    def fit_bootstrap(self, *args, **kwargs):
        raise NotImplementedError("탐지기는 쓰지 않는다 (simulation/의 남은 시간 예측용)")


def lagged(x, count):
    """[x, 1분 전, ..., count분 전]. 앞쪽 모자란 곳은 첫 값으로 채우고, 빠진 과거 값은 그다음 분의 값으로 메운다."""
    x = np.asarray(x, float)
    out = [x]
    for k in range(1, count + 1):
        n = min(k, len(x))
        old = np.concatenate([np.full(n, x[0]), x[:len(x) - n]])
        out.append(np.where(np.isnan(old), out[-1], old))
    return out


def possible_pressures(P, states, count, max_gap):
    """끝에서 count분 전까지의 압력에 빠진 분이 있을 때, 가능한 압력 기록들. 판단할 수 없으면 빈 목록이다.
    states: 가능한 운전 상태 배열들 (전력이 빠지지 않았으면 하나).

    운전 상태가 그대로면 압력은 앞값에서 뒷값으로 한 방향으로 변한다. 상태가 바뀌는 사이에 빠졌거나 max_gap분 이상
    빠졌으면 앞뒤 값 밖으로 나갔다가 돌아올 수 있어(냉각 끝의 최저 압력) 판단하지 않는다.
    선형식의 최댓값과 최솟값은 앞값에서 뒷값으로 한 번에 바뀌는 경로에서 나온다. 그래서 바뀌는 분만 달리해 모두 만든다.
    (트리 보정층까지 더한 값에서는 어림이다.)"""
    P = np.asarray(P, float)
    n, first = len(P), max(0, len(P) - 1 - count)
    known = np.flatnonzero(~np.isnan(P))
    if not len(known) or known[-1] != n - 1:
        return []
    out = [P]
    for left, right in zip(known[:-1], known[1:]):
        if right - left == 1 or right <= first:
            continue
        if right - left > max_gap or any((s[left:right + 1] != s[left]).any() for s in states):
            return []
        out = [np.r_[p[:left + 1], np.full(j - left - 1, P[left]), np.full(right - j, P[right]), p[right:]]
               for p in out for j in range(max(left + 1, first), right + 1)]
    return out if known[0] <= first else []


class PlantVirtual:
    """압력(포화온도), 운전 상태, 주변 온도로 고내 온도를 추정한다.

    압력이 없는 분은 NaN이다 (추정할 근거가 없다). 최근 몇 분 중 일부만 빠졌으면 그다음 분의 압력으로 메워 추정한다."""

    uses_ambient = True
    LAGS = 5
    CONTEXT = 5     # predict()가 앞쪽에서 더 필요로 하는 분 수

    def _base_X(self, P, u, d, Ta):
        """상태마다 다른 계수: 최근 6분의 포화온도, 주변 온도, 직전 5분의 상태."""
        Ts = lagged(sim_models.tsat_r134a(np.asarray(P, float)), self.LAGS)
        U, D = lagged(u, self.LAGS), lagged(d, self.LAGS)
        cols = np.column_stack([np.ones(len(U[0])), *Ts, Ta, *U[1:], *D[1:]])
        on, df = U[0][:, None], D[0][:, None]
        return np.column_stack([cols * (1 - on - df), cols * on, cols * df])

    def _tree_X(self, P, u, d, since, Ta):
        """simulation/models.py의 pressure_features()에 주변 온도를 더한 것."""
        Ts = lagged(sim_models.tsat_r134a(np.asarray(P, float)), 3)
        return np.column_stack([Ts[0], Ts[1], Ts[3], Ts[0] - Ts[3], u, d, since, Ta])

    def fit(self, P, u, d, since, Ta, T):
        T = np.asarray(T, float)
        X = self._base_X(P, u, d, Ta)
        self.base = Ridge(alpha=1.0, fit_intercept=False).fit(X, T)
        self.m = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, random_state=0)
        self.m.fit(self._tree_X(P, u, d, since, Ta), T - self.base.predict(X))
        return self

    def predict(self, P, u, d, since, Ta):
        out, ok = np.full(len(P), np.nan), ~np.isnan(np.asarray(P, float))
        if ok.any():
            out[ok] = self._base_X(P, u, d, Ta)[ok] @ self.base.coef_ + self.m.predict(self._tree_X(P, u, d, since, Ta)[ok])
        return out
