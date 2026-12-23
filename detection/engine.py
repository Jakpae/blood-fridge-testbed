"""1분 단위 스트리밍 탐지 엔진.

simulation/detect.py의 배치 처리(raw_signals → scores → alarms → onset_estimate → attribute)와
simulation/step3_evaluate.py의 복원 로직을 "지금 들어온 1분"만 계산하도록 옮겼다.

배치와 다른 점 (의도된 차이)
1. 인과성: 배치는 에피소드 전체를 한 번에 보지만, 스트리밍은 지금까지의 데이터만 본다.
   - PowerState.predict()는 5분보다 짧은 '제상'을 컴프레서 기동 전류로 보고 냉각으로 바로잡는다. 배치는 뒤를 보고
     판단하지만, 스트리밍에서는 방금 시작된 제상도 짧아 보인다. 그대로 쓰면 제상이 시작될 때마다 컴프레서가
     엉뚱한 온도에서 켜진 것으로 읽혀 switch 오경보가 난다 (#173). 그래서 live_states()가 끝자락을 따로 판단한다.
   - 원인 판별(attribute)은 배치가 [경보 시점, 에피소드 끝]을 쓰는 반면, 스트리밍은 [추정 시작, 지금]을 쓰고
     경보가 이어지는 동안 매분 다시 계산한다.
2. 버퍼: 최근 buffer_min분(기본 1440)만 보관한다. since(상태 지속 시간)는 600분에서 잘리므로
   버퍼가 600 + WINDOW_H분보다 길면 결과에 영향이 없다.
3. 예열: 처음 WINDOW_H(30)분은 점수만 계산하고 경보는 내지 않는다 (배치 임계값·평가와 같은 기준).
   재시작할 때는 state_dict()로 저장한 상태를 load_state()로 되살려 예열을 건너뛴다 (service.py).
4. 결측 입력: T, P가 빠지면 NaN으로 둔다 (배치와 같다. CUSUM은 NaN에서 값을 유지한다).
   W, Ta가 빠진 분은 복원에는 직전 값을 이어 쓰지만, 전력을 증거로 쓰는 검사에서는
   그 분의 운전 상태를 '모름'으로 둔다. 직전 상태를 사실로 보면 두절 중의 냉각 가동을 놓쳐 오경보가 난다.
   - thermal: 두절 내내 냉각한 경우와 내내 정지한 경우의 예측 사이를 가능한 범위로 본다. 범위 안이면 판단을 보류하고
     (NaN, CUSUM 유지) 벗어나면 벗어난 만큼만 잔차로 쓴다. 검사를 끄지 않으므로 전력 메시지를 드문드문 막는 것으로는
     탐지를 피하기 어렵다. 전력을 완전히 막으면 이 검사는 힘을 잃고, 그 상황은 ChannelWatch(power_lost)가 알린다.
   - switch: 두절과 맞닿은 전환은 실제 전환 시각을 모르므로 쓰지 않는다.
   - virtual, virtual_pt: 냉각과 정지에 더해, 제상 때가 됐으면 제상이 시작됐을 경우도 가능한 범위에 넣는다 (#190).
"""
from __future__ import annotations

import hashlib
import json
from collections import deque
from dataclasses import dataclass, field

import numpy as np

from ._simlib import sim_config, sim_detect, sim_models
from .fast_trees import speed_up
from .plant_models import possible_pressures

H = sim_config.WINDOW_H
CUSUM_K = sim_config.CUSUM_K
Z_CLIP = sim_config.Z_CLIP
FLOOR = sim_config.THERMAL_SCALE_FLOOR
POINTWISE = sim_detect.POINTWISE
ONE_SIDED_LOW = sim_detect.ONE_SIDED_LOW
FINAL_MODULES = sim_detect.CONFIGS[list(sim_detect.CONFIGS)[-1]]
POINT_ONSET = {"z_T", "z_P", "maha", "virtual_pt"}   # step3_evaluate와 같다: 이 모듈이면 경보 시점을 시작으로 본다
ATTR_SIGNALS = ("virtual", "thermal_P", "switch_P", "thermal", "switch")
STATE_NAMES = {0: "idle", 1: "cool", 2: "defrost"}
HIDDEN_CYCLE_MIN = 5   # 컴프레서의 가동·정지·제상은 이보다 짧게 끝나지 않는다고 본다 [분]
MIN_DEFROST = 5        # PowerState.predict()의 min_defrost와 같다: 이보다 짧은 '제상'은 기동 전류로 본다 [분]
DEFROST_GUESS = 0.75   # virtual_pt 점수가 임계값의 이 비율을 넘을 만큼 어긋나야 숨은 제상을 의심한다 (#190)
DEFROST_EARLY = 0.9    # 제상이 정상 운전에서 본 가장 짧은 주기보다 이 비율까지 일찍 올 수 있다고 본다
MIN_BUFFER = 600 + H + 10
STATE_VERSION = 2      # 2: cols에 W_miss(전력 결측 여부) 추가. 1은 결측 표시 없이 이어 쓴다


def artifact_id(art: dict) -> str:
    """아티팩트를 구별하는 짧은 지문. 학습 메타데이터(학습 시간 포함)와 임계값으로 만든다.
    다른 아티팩트로 저장한 엔진 상태를 잘못 이어 쓰지 않게 하는 용도다."""
    blob = json.dumps({"meta": art.get("_meta", {}), "thr": {k: float(v) for k, v in art["thr"].items()}},
                      sort_keys=True, default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


class StateMismatch(ValueError):
    """저장한 엔진 상태를 이 엔진에 이어 쓸 수 없다 (버전, 아티팩트, 모듈, 형식이 다름)."""


@dataclass
class MinuteResult:
    index: int                 # 엔진이 받은 몇 번째 분인지 (0부터)
    bin_ts: int
    T_rep: float               # NaN이면 결측
    T_est: float
    state: str
    scores: dict
    alarm: bool
    events: list = field(default_factory=list)   # det/alarm으로 보낼 이벤트 dict
    signals: dict = field(default_factory=dict)  # 원신호 (디버그·회귀 테스트용)
    method: str = "reported"   # T_est를 만든 방법: reported | virtual | thermal | gap_thermal


def _nan(x):
    return float("nan") if x is None else float(x)


def _outside(x, lo, hi):
    """x가 [lo, hi] 안이면 NaN, 밖이면 가까운 쪽 경계."""
    return float("nan") if lo <= x <= hi else float(np.clip(x, lo, hi))


def possible_states(state, miss):
    """전력이 빠진 분(miss)의 운전 상태를 '가장 많이 냉각'과 '가장 적게 냉각' 두 가지로 채운다.
    state는 빠진 분을 직전 상태로 채운 배열이다.

    두절 앞뒤 상태가 같고 길이가 HIDDEN_CYCLE_MIN분보다 짧으면, 그 사이에 다른 상태가 시작했다가 끝날 수 없으므로
    상태를 아는 것으로 본다. 그 밖에는 (아직 끝나지 않은 두절 포함) 내내 냉각과 내내 정지를 모두 가능하다고 본다.
    제상과 맞닿은 두절은 가장 적게 냉각한 쪽을 제상으로 둔다."""
    cold, warm = state.copy(), state.copy()
    edge = np.flatnonzero(np.diff(np.r_[False, miss, False].astype(int)))
    for i, j in zip(edge[::2], edge[1::2]):
        left, right = state[max(i - 1, 0)], state[j] if j < len(state) else None
        if left == right and j - i < HIDDEN_CYCLE_MIN:
            cold[i:j] = warm[i:j] = left
            continue
        cold[i:j] = 1
        warm[i:j] = 2 if 2 in (left, right) else 0
    return cold, warm


def defrost_paths(state, miss, length, lags):
    """전력이 빠진 동안 제상이 있었을 때의 운전 상태들 (#190). (확인된 제상, 추측한 제상) 두 목록이다.

    지금 이어지거나 최근 lags분 안에 끝난 제상 구간 [s, e)를 하나씩 가정하고, 전력을 받은 분과 모순되지 않는 것만 남긴다.
    확인된 제상은 구간의 일부가 실제로 보인 것이다. 추측한 제상은 통째로 가려져 있었는지조차 모르므로, 부르는 쪽이
    제상 주기로 걸러야 한다.
    가상 센서는 지금 상태가 이어진 시간과 최근 lags분의 상태만 쓰므로, 그 값이 같은 가정은 하나만 만든다.
    length: 정상 운전에서 본 가장 긴 제상 [분]."""
    seen, guess, n, keys = [], [], len(state), set()
    cold, warm = possible_states(state, miss)
    unknown = cold != warm
    heat = (state == 2) & ~miss                    # 실제로 본 제상
    for e in range(max(1, n - lags), n + 1):
        shortest = 1 if e == n else MIN_DEFROST    # 끝난 제상은 5분 이상이었다고 본다
        for s in range(max(0, e - length), e - shortest + 1):
            inside = slice(s, e)
            if not unknown[inside].any() or not (heat | unknown)[inside].all():
                continue
            if (s > 0 and heat[s - 1]) or (e < n and heat[e]):
                continue                           # 앞뒤로 제상이 더 보이면 이 구간이 전부가 아니다
            for before in (0, 1):
                for after in (0, 1):
                    x = np.where(unknown, before, state)
                    x[inside] = 2
                    x[e:] = np.where(unknown[e:], after, state[e:])
                    run = int(np.argmin((x == x[-1])[::-1])) or n
                    key = (*x[-lags - 1:], run)
                    if key not in keys:
                        keys.add(key)
                        (seen if heat[inside].any() else guess).append(x)
    return seen, [] if seen else guess             # 제상이 보였으면 바로 앞뒤에 또 숨어 있었다고 보지 않는다


def heater_on(power, W):
    """제상 히터가 켜진 것으로 보이는 분. 기동 전류는 제상 전력 하한(def_floor)으로 거른다."""
    W = np.asarray(W, float)
    return (power.map[power.gmm.predict(W.reshape(-1, 1))] == 2) & (W >= getattr(power, "def_floor", -np.inf))


def heater_tail(power, W):
    """W의 끝에서 제상 히터로 보이는 분이 몇 분째 이어지는지 센다 (MIN_DEFROST분까지만)."""
    tail = np.asarray(W[-MIN_DEFROST:], float)
    if not len(tail):
        return 0
    heater = heater_on(power, tail)
    return len(tail) if heater.all() else int(np.argmin(heater[::-1]))


def cut_defrosts(power, W, miss):
    """전력이 빠진 구간과 맞닿은 제상 분들의 위치. 일부가 가려져 짧게 보이는 것이므로 기동 전류로 보지 않는다 (#190).
    기동 전류가 제상 하한(def_floor)을 넘는 장비에서는 두절과 맞닿은 기동도 제상으로 읽는다. 둘을 가릴 수 없기 때문이다."""
    out = []
    edge = np.flatnonzero(np.diff(np.r_[False, miss, False].astype(int)))
    for i, j in zip(edge[::2], edge[1::2]):
        after = [k for k in range(j, min(j + MIN_DEFROST, len(W))) if not miss[j:k + 1].any()]
        before = [k for k in range(i - 1, max(i - 1 - MIN_DEFROST, -1), -1) if not miss[k:i].any()]
        for side in (after, before):
            if side:
                heater = heater_on(power, W[side])
                out += side[:len(side) if heater.all() else int(np.argmin(heater))]
    return out


def live_states(power, W, miss=None):
    """지금까지의 전력으로 본 운전 상태와, 방금 기동으로 밝혀진 분의 위치(없으면 None).

    끝에서 이어지는 MIN_DEFROST분 미만의 제상은 아직 짧은지 알 수 없으므로 냉각으로 바꾸지 않고 제상으로 둔다.
    나중에 MIN_DEFROST분을 채우지 못하고 냉각으로 이어지면 사실은 컴프레서 기동이었던 것이다. 그때 기동한 분을 알려
    switch 검사가 빠지지 않게 한다 (기동 전류가 제상 전력만큼 큰 장비)."""
    state = power.predict(W)
    if miss is not None and miss.any():
        state[cut_defrosts(power, W, miss)] = 2
    n = heater_tail(power, W)
    if 0 < n < MIN_DEFROST:
        state[-n:] = 2
    if n == 0 and state[-1] == 1:
        i = len(W) - 1 - heater_tail(power, W[:-1])
        if 0 < i < len(W) - 1 and state[i] == 1 and state[i - 1] == 0:
            return state, i
    return state, None


class StreamingDetector:
    def __init__(self, art: dict, buffer_min: int = 1440, modules=FINAL_MODULES):
        if buffer_min < MIN_BUFFER:
            raise ValueError(f"buffer_min은 {MIN_BUFFER}분 이상이어야 한다")
        self.art = art
        self.th = speed_up(art["thermal"], "g")
        self.virtual = speed_up(art["virtual"], "m")
        self.two_minutes = getattr(self.th, "uses_next", False)          # 이전 형식의 아티팩트(simulation/ 모델)는 False
        self.ambient = getattr(self.virtual, "uses_ambient", False)
        self.context = getattr(self.virtual, "CONTEXT", 3)               # 가상 센서가 앞쪽에서 더 필요로 하는 분 수
        self.defrost = art.get("defrost")        # 정상 운전의 제상 주기와 길이. 없으면(#190 이전 아티팩트) 숨은 제상을 따지지 않는다
        self.modules = list(modules)
        self.n_max = buffer_min
        self.cols = {k: deque(maxlen=buffer_min) for k in ("ts", "T", "P", "W", "Ta", "W_miss")}
        self.sig_hist = {k: deque(maxlen=buffer_min) for k in ATTR_SIGNALS}
        self.score_hist = {m: deque(maxlen=buffer_min) for m in self.modules}
        self.cusum = {}            # 모듈 → (sp, sn)
        self.count = 0             # 지금까지 받은 분 수
        self._last_W = self._last_Ta = None
        # 경보 상태
        self.alarm = False
        self.alarm_info = None     # dict: start_count, onset_count, module, cause
        self.roll_T = None         # 복원용 열모델 굴림 현재값 (경보 중)
        self.gap_T = None          # 결측 구간 복원용 굴림 현재값
        self.hidden_defrost = None # 전력이 빠진 동안 제상이 시작됐다고 처음 추측한 분 (count)

    # ------------------------------------------------------------------ 상태 저장·복원
    @property
    def last_bin_ts(self) -> int | None:
        """마지막으로 처리한 분 구간의 시작 시각 (아직 없으면 None)."""
        return int(self.cols["ts"][-1]) if self.cols["ts"] else None

    def state_dict(self) -> dict:
        """재시작 뒤 그대로 이어 갈 수 있는 상태 전부 (아티팩트 제외). JSON으로 저장할 수 있다 (NaN 포함)."""
        fl = lambda d: {k: [float(x) for x in v] for k, v in d.items()}
        return {
            "version": STATE_VERSION, "artifact": artifact_id(self.art), "modules": self.modules,
            "buffer_min": self.n_max, "count": self.count,
            "cols": {"ts": [int(x) for x in self.cols["ts"]], **fl({k: v for k, v in self.cols.items() if k != "ts"})},
            "sig_hist": fl(self.sig_hist), "score_hist": fl(self.score_hist),
            "cusum": {k: [float(sp), float(sn)] for k, (sp, sn) in self.cusum.items()},
            "last_W": self._last_W, "last_Ta": self._last_Ta,
            "alarm": self.alarm, "alarm_info": self.alarm_info,
            "roll_T": None if self.roll_T is None else float(self.roll_T),
            "gap_T": None if self.gap_T is None else float(self.gap_T),
            "hidden_defrost": self.hidden_defrost,
        }

    def load_state(self, st: dict):
        """state_dict()로 저장한 상태를 되살린다. 맞지 않으면 StateMismatch를 내고 아무것도 바꾸지 않는다."""
        try:
            if st.get("version") == 1:   # 이전 형식: 어느 분의 전력이 빠졌는지 모르므로 모두 받은 것으로 본다
                st = {**st, "version": STATE_VERSION,
                      "cols": {**st["cols"], "W_miss": [0.0] * len(st["cols"]["ts"])}}
            if st.get("version") != STATE_VERSION:
                raise StateMismatch(f"상태 형식 버전이 다르다 ({st.get('version')} != {STATE_VERSION})")
            if st.get("artifact") != artifact_id(self.art):
                raise StateMismatch("다른 아티팩트로 저장한 상태다")
            if list(st["modules"]) != self.modules:
                raise StateMismatch("탐지 모듈 구성이 다르다")
            n = len(st["cols"]["ts"])
            lens = [len(v) for v in (*st["cols"].values(), *st["sig_hist"].values(), *st["score_hist"].values())]
            if set(st["cols"]) != set(self.cols) or set(st["sig_hist"]) != set(self.sig_hist) \
                    or set(st["score_hist"]) != set(self.score_hist) or any(x != n for x in lens) \
                    or n > int(st["count"]) or (n == 0) != (int(st["count"]) == 0):
                raise StateMismatch("버퍼 길이나 항목이 맞지 않는다")
            if bool(st["alarm"]) != (st["alarm_info"] is not None):
                raise StateMismatch("경보 상태가 맞지 않는다")
            m = self.n_max
            cols = {k: deque(v, maxlen=m) for k, v in st["cols"].items()}
            sig_hist = {k: deque(v, maxlen=m) for k, v in st["sig_hist"].items()}
            score_hist = {k: deque(v, maxlen=m) for k, v in st["score_hist"].items()}
            cusum = {k: (float(a), float(b)) for k, (a, b) in st["cusum"].items()}
            count = int(st["count"])
            hidden = st.get("hidden_defrost")                # #190 이전에 저장한 상태에는 없다
            if hidden is not None and (type(hidden) is not int or not 0 <= hidden <= count):
                raise StateMismatch("숨은 제상 기록이 맞지 않는다")
        except (KeyError, TypeError, ValueError) as e:
            if isinstance(e, StateMismatch):
                raise
            raise StateMismatch(f"상태 파일 형식이 잘못되었다: {e!r}") from e
        self.cols, self.sig_hist, self.score_hist, self.cusum, self.count = cols, sig_hist, score_hist, cusum, count
        self._last_W, self._last_Ta = st["last_W"], st["last_Ta"]
        self.alarm, self.alarm_info = bool(st["alarm"]), st["alarm_info"]
        self.roll_T, self.gap_T = st["roll_T"], st["gap_T"]
        self.hidden_defrost = hidden

    # ------------------------------------------------------------------ 입력
    def process(self, bin_ts: int, T=None, P=None, W=None, Ta=None) -> MinuteResult | None:
        """1분 구간의 평균값을 넣는다. P는 bar (simulation과 같은 단위). W가 아직 한 번도 없으면 None."""
        W, Ta = _nan(W), _nan(Ta)
        miss = float(np.isnan(W))
        if miss:
            if self._last_W is None:
                return None
            W = self._last_W
        if np.isnan(Ta):
            if self._last_Ta is None:
                return None
            Ta = self._last_Ta
        self._last_W, self._last_Ta = W, Ta
        for k, v in (("ts", bin_ts), ("T", _nan(T)), ("P", _nan(P)), ("W", W), ("Ta", Ta), ("W_miss", miss)):
            self.cols[k].append(v)
        res = self._step()
        self.count += 1
        return res

    # ------------------------------------------------------------------ 계산
    def _arrays(self):
        return {k: np.asarray(v, float) for k, v in self.cols.items()}

    def _step(self) -> MinuteResult:
        art = self.art
        a = self._arrays()
        T, P, W, Ta = a["T"], a["P"], a["W"], a["Ta"]
        n = len(T)
        t = n - 1
        miss = a["W_miss"] > 0
        state, started = live_states(art["power"], W, miss)
        u, d, since = sim_models.state_features(state)

        Tv = self._virtual_temp(P, Ta, u, d, since)

        sig = {}
        sig["z_T"] = T[t]
        sig["z_P"] = P[t]
        x = np.array([T[t], P[t]]) - art["mu_TP"]
        sig["maha"] = float(np.sqrt(x @ art["icov_TP"] @ x))
        sig["cusum_T"] = T[t]
        sig["virtual"] = T[t] - Tv[t]
        if self.ambient and (miss[max(0, t - H):].any() or np.isnan(P[max(0, t - self.context):]).any()):
            sig["virtual"] = T[t] - self._virtual_range(T, P, Ta, state, miss, t)
        sig["virtual_pt"] = sig["virtual"]
        if miss[max(0, t - H):t + self.two_minutes].any():      # 새 열모델은 지금 분의 상태도 쓴다
            T_sim, Tv_sim = self._open_loop_range(T, Tv, Ta, state, miss, t)
        else:
            T_sim, Tv_sim = self._open_loop_last(T, Tv, Ta, u, d, since, t)
        sig["thermal"] = T[t] - T_sim
        sig["thermal_P"] = Tv[t] - Tv_sim
        sig["switch"] = sig["switch_P"] = np.nan
        s = t if started is None else started      # 전환을 판단할 분 (대개 지금)
        if s >= 1 and not miss[s - 1:t + 1].any():
            on = state[s] == 1 and state[s - 1] == 0
            off = state[s] == 0 and state[s - 1] == 1
            if on or off:
                ref = art["switch_T"][0 if on else 1]
                sig["switch"] = T[s - 1] - ref
                sig["switch_P"] = Tv[s - 1] - ref
        for k in ATTR_SIGNALS:
            self.sig_hist[k].append(sig[k])

        scores = self._scores(sig)
        for m in self.modules:
            self.score_hist[m].append(scores[m])
        fired = [m for m in self.modules if scores[m] > art["thr"][m]]
        # 예열: 처음 WINDOW_H분은 열모델 창이 차지 않아 경보를 내지 않는다.
        # (simulation의 임계값은 [WINDOW_H:] 구간으로 정했고, step3 평가도 처음 WINDOW_H분을 제외한다)
        if self.count < H:
            fired = []
        alarm = bool(fired)

        res = MinuteResult(index=self.count, bin_ts=int(a["ts"][t]), T_rep=float(T[t]), T_est=float(T[t]),
                           state=STATE_NAMES[int(state[t])], scores=scores, alarm=alarm, signals=sig)
        inputs = (Ta, u, d, since)
        if alarm and not self.alarm:
            self._alarm_start(res, fired[0], T, Tv, inputs, t)
        elif alarm and self.alarm:
            self._alarm_continue(res, T, Tv, inputs, t)
        elif not alarm and self.alarm:
            self._alarm_end(res)
        if not alarm:
            self._normal_estimate(res, T, inputs, t)
        self.alarm = alarm
        return res

    def _virtual_temp(self, P, Ta, u, d, since, last=H + 1):
        """가상 온도 센서로 마지막 last분을 추정한다 (그 앞은 NaN). 지연값에 필요한 앞쪽 몇 분을 함께 넣는다."""
        n = len(P)
        out = np.full(n, np.nan)
        k0 = max(0, n - last - self.context)
        sl = slice(k0, n)
        pad = max(0, self.context + 1 - (n - k0))   # 처음 몇 분은 앞을 첫 값으로 채운다 (pressure_features의 지연값 처리와 같음)
        f = lambda x: np.concatenate([np.full(pad, x[k0]), x[sl]]) if pad else x[sl]
        extra = (f(Ta),) if self.ambient else ()
        out[sl] = self.virtual.predict(f(P), f(u), f(d), f(since), *extra)[pad:]
        if self.ambient:
            out[:self.context] = np.nan             # 처음 몇 분은 지연값이 모자라 추정하지 않는다 (batch.py와 같다)
        return out

    def _virtual_range(self, T, P, Ta, state, miss, t):
        """최근에 압력이나 전력이 빠졌을 때의 가상 온도. 빠진 동안 가능했던 압력 경로와 운전 상태로 모두 추정해,
        보고 온도가 그 범위를 벗어나면 가까운 쪽 경계를 돌려준다. 압력으로 추정할 수 없는 분은 NaN이다.
        범위 안이면 판단을 미룬다(NaN, 누적 점수 유지). 짧게 막아 점수를 깎는 공격을 막기 위해서다.
        전력이 HIDDEN_CYCLE_MIN분 이상 이어서 끊겼을 때만 어긋남을 0으로 보아 점수를 줄인다. 그대로 두면 두절이 긴 동안
        범위를 살짝 벗어난 분만 쌓여 정상인데도 경보가 난다. 이만큼 끊기면 power_lost가 따로 울린다.
        제상 중에는 압력이 올라가 온도를 높게 추정한다. 전력이 빠진 동안 제상이 있었을 수 있으면 그 경우도 범위에 넣는다 (#190)."""
        k0 = max(0, t - self.context - HIDDEN_CYCLE_MIN)
        states = possible_states(state, miss) if miss[max(0, t - H):].any() else (state,)
        paths = possible_pressures(P[k0:], [s[k0:] for s in states], self.context, HIDDEN_CYCLE_MIN)
        if not paths or np.isnan(T[t]):
            return np.nan
        temps = lambda ss: [self._virtual_temp(p, Ta[k0:], *(x[k0:] for x in f), last=1)[-1]
                            for f in map(sim_models.state_features, ss) for p in paths]
        est = temps(states)
        if self.defrost and miss[max(0, t - H):].any():
            seen, guess = defrost_paths(state, miss, self.defrost["length"], self.context)
            est += temps(seen)
            # 제상을 모르면 온도를 높게 추정한다. 그래서 보고 온도가 범위보다 낮을 때만 숨은 제상을 의심한다
            med, sc = self.art["scale"]["virtual_pt"]
            if guess and (min(est) - T[t] + med) / sc > DEFROST_GUESS * self.art["thr"]["virtual_pt"]:
                hidden = temps(guess)
                if min(hidden) < min(est) and self._defrost_due(state, miss, t):
                    est += hidden
        if miss[max(0, t - HIDDEN_CYCLE_MIN + 1):].all():
            return float(np.clip(T[t], min(est), max(est)))
        return _outside(T[t], min(est), max(est))

    def _defrost_due(self, state, miss, t):
        """전력이 빠진 동안 제상이 시작됐다고 볼 수 있는 때인지 정한다 (#190).

        아무 때나 인정하면, 전력을 막은 공격자가 온도를 1 °C쯤 낮춰 말해도 "제상일 수 있다"며 계속 넘어간다.
        그래서 마지막으로 본 제상에서 한 주기가 거의 지났을 때만, 그리고 한 주기에 한 번(제상 하나의 길이)만 인정한다."""
        every, length = self.defrost["every"] * DEFROST_EARLY, self.defrost["length"]
        used = self.hidden_defrost
        if used is not None and self.count - used < length + self.context:
            return True
        real = np.flatnonzero((state == 2) & ~miss)
        last = max(real[-1] if len(real) else -np.inf,
                   -np.inf if used is None else t - (self.count - used) + length)
        if t - last < every - length:
            return False
        self.hidden_defrost = self.count
        return True

    def _advance(self, T, Ta, feats, i):
        """열모델로 i분 → i+1분을 굴린다. feats는 T의 줄마다 쓸 (u, d, since) 배열이다."""
        at = lambda j: tuple(np.array([f[k][j] for f in feats], float) for k in range(3))
        nxt = {"nxt": at(i + 1)} if self.two_minutes else {}
        return self.th.step(T, np.full(len(T), Ta[i]), *at(i), **nxt)

    def _open_loop_last(self, T, Tv, Ta, u, d, since, t):
        """ThermalModel.open_loop()의 마지막 한 점: t-H의 값에서 출발해 t-H..t-1의 입력으로 H분 굴린다.
        보고 온도(T)와 가상 센서(Tv) 두 출발점을 한 번에 굴린다."""
        if t < H:
            return np.nan, np.nan
        sim = np.array([T[t - H], Tv[t - H]], float)
        for i in range(t - H, t):
            ok = ~np.isnan(sim)
            if not ok.any():
                break
            nxt = np.full(2, np.nan)
            nxt[ok] = self._advance(sim[ok], Ta, [(u, d, since)] * int(ok.sum()), i)
            sim = nxt
        return float(sim[0]), float(sim[1])

    def _open_loop_range(self, T, Tv, Ta, state, miss, t):
        """창 안에 전력이 빠진 분이 있을 때의 예측값. 그동안 가장 많이 냉각한 경우와 가장 적게 냉각한 경우의
        예측 사이는 실제로 가능했던 온도다. 측정값이 범위 안이면 판단할 수 없으므로 NaN(누적 점수 유지),
        벗어나면 가까운 쪽 경계를 돌려준다."""
        if t < H:
            return np.nan, np.nan
        feats = [sim_models.state_features(s) for s in possible_states(state, miss)]
        # 네 줄을 한 번에 굴린다: (보고 온도, 가상 센서) × (가장 많이 냉각, 가장 적게 냉각)
        sim = np.array([T[t - H], Tv[t - H]] * 2, float)
        ok = ~np.isnan(sim)
        rows = [f for f, use in zip([feats[0], feats[0], feats[1], feats[1]], ok) if use]
        for i in range(t - H, t):
            sim[ok] = self._advance(sim[ok], Ta, rows, i)
        return tuple(_outside(x, *sorted(ab)) for x, ab in ((T[t], sim[[0, 2]]), (Tv[t], sim[[1, 3]])))

    def _scores(self, sig):
        art = self.art
        out = {}
        for name in self.modules:
            x = sig[name]
            med, sc = art["scale"][name]
            if name in ONE_SIDED_LOW:
                sc = max(sc, FLOOR)
            z = (x - med) / sc
            if name in POINTWISE:
                out[name] = 0.0 if np.isnan(z) else float(abs(z))
                continue
            sp, sn = self.cusum.get(name, (0.0, 0.0))
            if self.count > 0 and not np.isnan(z):   # detect.cusum()은 첫 점을 0으로 두고 1번째부터 누적한다
                zc = float(np.clip(z, -Z_CLIP, Z_CLIP))
                k = 2.0 if name in ONE_SIDED_LOW else CUSUM_K
                sp, sn = max(0.0, sp + zc - k), max(0.0, sn - zc - k)
            self.cusum[name] = (sp, sn)
            out[name] = sn if name in ONE_SIDED_LOW else max(sp, sn)
        return out

    # ------------------------------------------------------------------ 경보와 복원
    def _hist_index(self, count):
        """엔진 누적 분 번호 → 현재 버퍼 위치 (버퍼 밖이면 0)."""
        return max(0, count - (self.count - (len(self.cols["T"]) - 1)))

    def _onset(self, module, t):
        if module in POINT_ONSET:
            return t
        s = self.score_hist[module]
        i = t
        while i > 0 and s[i - 1] > 0:
            i -= 1
        return i

    def _attribute(self, t0, t1):
        sig = {k: np.asarray(v, float) for k, v in self.sig_hist.items()}
        return sim_detect.attribute(sig, self.art, t0, t1)

    def _roll_from(self, T0, inputs, start, end):
        """ThermalModel.rollout()과 같다: start 위치의 값 = T0, 이후 start..end-1의 입력으로 한 분씩 굴린다."""
        Ta, u, d, since = inputs
        v = np.array([T0], float)
        for i in range(start, end):
            v = self._advance(v, Ta, [(u, d, since)], i)
        return float(v[0])

    def _alarm_start(self, res, module, T, Tv, inputs, t):
        on = self._onset(module, t)
        cause = self._attribute(on, t + 1)
        T0 = T[on - 1] if on >= 1 and not np.isnan(T[on - 1]) else Tv[on] if not np.isnan(Tv[on]) else np.nan
        self.roll_T = self._roll_from(T0, inputs, on, t) if not np.isnan(T0) else np.nan
        onset_count = self.count - (t - on)
        self.alarm_info = dict(start_count=self.count, start_t=t, onset_count=onset_count, module=module, cause=cause,
                               onset_ts=int(self.cols["ts"][on]))
        self._set_estimate(res, Tv, t)
        res.events.append(dict(event="start", module=module, sensors=cause, onset_ts=self.alarm_info["onset_ts"],
                               T_rep=res.T_rep, T_est=res.T_est))

    def _alarm_continue(self, res, T, Tv, inputs, t):
        info = self.alarm_info
        Ta, u, d, since = inputs
        if not np.isnan(self.roll_T):
            self.roll_T = self._roll_from(self.roll_T, inputs, t - 1, t)
        # 원인 판별을 [경보 시점, 지금]으로 다시 한다 (배치의 attribute(sig, art, hit, n)에 해당)
        start = self._hist_index(info["start_count"])
        info["cause"] = self._attribute(start, t + 1)
        self._set_estimate(res, Tv, t)

    def _alarm_end(self, res):
        info = self.alarm_info
        res.events.append(dict(event="end", module=info["module"], sensors=info["cause"], onset_ts=info["onset_ts"],
                               T_rep=res.T_rep, T_est=res.T_est))
        self.alarm_info = None
        self.roll_T = None

    def _set_estimate(self, res, Tv, t):
        """step3_evaluate와 같다: 온도만 거짓('T', '?') → 가상 온도 센서, 온도·압력 모두 거짓 → 전력 기반 열 모델.
        압력이 빠져 가상 센서가 값을 내지 못하는 분도 열 모델로 복원한다."""
        if self.alarm_info["cause"] in ("T", "?") and not (self.ambient and np.isnan(Tv[t])):
            res.T_est, res.method = float(Tv[t]), "virtual"
        else:
            res.T_est, res.method = float(self.roll_T), "thermal"

    def _normal_estimate(self, res, T, inputs, t):
        """경보가 없을 때: 보고값을 그대로 쓴다. 보고값이 빠진 구간은 마지막 보고값에서 열모델로 굴린다
        (step3_evaluate의 누락 복원 '열 모델(전력)'과 같다)."""
        if not np.isnan(T[t]):
            self.gap_T = None
            return
        if self.gap_T is None:
            last = T[t - 1] if t >= 1 else np.nan
            self.gap_T = last
        elif not np.isnan(self.gap_T):
            self.gap_T = self._roll_from(self.gap_T, inputs, t - 1, t)
        res.T_est, res.method = float(self.gap_T), "gap_thermal"


POWER_LOST_MIN = 5   # 전력값(W)이 이 분 수만큼 연속으로 없으면 power_lost 경보 (#82)
ENV_LOST_MIN = 5     # 표시 온도(T)가 이 분 수만큼 연속으로 없으면 env_lost 경보 (#154)
POWER_LOST_WINDOW = 30   # 최근 이 분 수 가운데
POWER_LOST_IN_WINDOW = 15   # 이만큼 없으면, 이어지지 않아도 power_lost 경보 (#136)
LOST_END_IN_WINDOW = 5      # 이 이하로 줄어야 두절 경보가 끝난다 (규약 v1.6, #170)


class ChannelWatch:
    """채널 두절 감시. 전력(power_lost, #82)과 온도(env_lost, #154)에 하나씩 쓴다. 위변조 경보와 따로 동작한다.

    엔진은 W가 빠진 분의 운전 상태를 모르는 것으로 두므로, 전력이 끊길수록 위변조 검사가 약해진다.
    전력 채널이 독립 증거라는 전제가 깨진 상태이므로 따로 알린다.
    온도가 끊기면 비교할 보고값이 없어 위변조 검사가 멈춘다. 메시지를 늦추기만 해도 생기는 상태라 역시 따로 알린다.

    아래에서 '없다'는 그 채널의 값(W 또는 T)이 1분 구간에 하나도 없다는 뜻이다.
    - 시작: limit_min분 연속으로 없거나, 최근 30분 중 15분 이상 없을 때. 뒤의 조건은 4분 끊고 1분 통과시키는
      식으로 연속 조건만 피하는 방해를 잡는다 (#136).
    - 끝: limit_min분 연속으로 들어왔고, 최근 30분 중 없는 분이 5분 이하일 때. 시작보다 엄격하게 두어, 4분 끊고
      4분 통과시키는 식의 방해가 이어지는 동안 경보가 켜졌다 꺼지기를 되풀이하지 않게 한다 (규약 v1.6, #170).

    step()은 경보 상태가 바뀔 때 "start" 또는 "end"를 돌려준다."""

    def __init__(self, limit_min: int = POWER_LOST_MIN, module: str = "power_lost"):
        if limit_min < 1:
            raise ValueError(f"{module} 기준은 1분 이상이어야 한다")
        self.module = module
        self.limit = int(limit_min)
        self.limit_window = max(POWER_LOST_IN_WINDOW, self.limit)   # 연속 기준보다 먼저 울리지 않게 한다
        self.run = 0             # 연속으로 값이 없던 분 수
        self.ok_run = 0          # 연속으로 값이 있던 분 수
        self.recent = deque(maxlen=POWER_LOST_WINDOW)   # 최근 분: 값이 없으면 bin_ts, 있으면 None
        self.onset_ts = None     # 이번 두절이 시작된 분 (bin_ts)
        self.active = False

    def step(self, bin_ts: int, has_value: bool, outage: bool = False) -> str | None:
        """outage=True: 탐지기가 꺼져 있던 공백을 메운 분. 두절로 세지도, 끊긴 상태를 풀지도 않는다."""
        if outage:
            return None
        self.recent.append(None if has_value else int(bin_ts))
        lost = [ts for ts in self.recent if ts is not None]
        if has_value:
            self.run = 0
            self.ok_run += 1
            if not self.active:
                self.onset_ts = None
                return None
            # 최근 기록은 지우지 않는다. 지우면 5분 끊고 5분 통과시킬 때마다 새 경보가 난다.
            if self.ok_run >= self.limit and len(lost) <= LOST_END_IN_WINDOW:
                self.active = False
                return "end"
            return None
        self.ok_run = 0
        if self.run == 0 and not self.active:
            self.onset_ts = int(bin_ts)
        self.run += 1
        if not self.active and (self.run >= self.limit or len(lost) >= self.limit_window):
            if self.run < self.limit:
                self.onset_ts = lost[0]  # 드문드문 끊긴 경우: 최근 30분에서 처음 빠진 분
            self.active = True
            return "start"
        return None

    def event(self, kind: str, T_rep=None, T_est=None) -> dict:
        ev = {"event": kind, "module": self.module, "sensors": "?", "onset_ts": self.onset_ts,
              "T_rep": T_rep, "T_est": T_est}
        if kind == "end":
            self.onset_ts = None
        return ev

    def state_dict(self) -> dict:
        return {"limit": self.limit, "run": self.run, "onset_ts": self.onset_ts, "active": self.active,
                "ok_run": self.ok_run, "recent": list(self.recent)}

    def load_state(self, st: dict | None):
        if not st:
            return
        self.run, self.active = int(st["run"]), bool(st["active"])
        self.onset_ts = None if st["onset_ts"] is None else int(st["onset_ts"])
        # #136 이전에 저장한 상태에는 아래 두 값이 없다. 그때는 빈 창에서 다시 센다.
        self.ok_run = int(st.get("ok_run", 0))
        self.recent.clear()
        self.recent.extend(None if x is None else int(x) for x in st.get("recent", ()))


PowerWatch = ChannelWatch   # #154 이전 이름. 기본값이 전력 채널이라 그대로 쓸 수 있다 (network/experiments)
