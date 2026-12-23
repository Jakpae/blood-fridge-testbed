"""학습(보정) 아티팩트 만들기. simulation/step2_train.py의 train_one()을 옮기고 모델과 임계값 규칙을 고쳤다 (#173).

두 가지 입력을 지원한다.
1) --sim: simulation 물리 모델로 정상 운전 데이터를 만들어 학습한다 (에뮬레이터와 짝을 맞출 때).
   - --quick: 학습 4일, 검증 2일×4, 보정 2일×2 (약 20초)
   - 기본: step1_generate.py와 같은 분량 (학습 10일, 검증 2일×15, 보정 2일×10, 약 30초)
2) --csv: 실측 정상 운전 데이터 (1분 간격, `python -m detection export` 출력). 열: T, W, Ta와 P(bar) 또는 Te(°C).
   결측은 비워 둔다 (10분 이하는 보간). 앞 40%를 학습에 쓰고, 나머지를 1일 단위로 잘라
   검증과 보정에 2:1로 나눈다 (겹치지 않게). 최소 4일이 필요하다.
"""
from __future__ import annotations

import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from ._simlib import sim_config, sim_core, sim_detect, sim_models
from .batch import H, raw_signals
from .binning import fill_pressure_from_te
from .plant_models import PlantThermal, PlantVirtual

DAY = sim_config.DAY
THR_MARGIN = sim_config.THR_MARGIN
ALARM_YEARS = 1.0     # 모듈 하나마다 정상 운전에서 이 햇수에 한 번쯤 넘는 수준 (모듈이 8개면 합쳐서 한 해 8번쯤)
MIN_BLOCKS = 4        # 정상 구간이 이보다 적으면 분포를 맞추지 않고 최댓값만 쓴다
# 누적(CUSUM) 점수의 최소 임계값. 정상 자료의 점수가 모두 0에 가까우면 임계값도 0이 되어 작은 흔들림에 경보가 난다
THR_FLOOR = {"thermal": 2.0, "thermal_P": 2.0, "cusum_T": 3.0, "virtual": 3.0, "switch": 3.0, "switch_P": 3.0}
MODEL_VERSION = 2     # 2: plant_models.py의 열모델·가상 센서 (#173). 표시가 없는 아티팩트는 simulation/의 모델이다


def rmse(a, b):
    return float(np.sqrt(np.nanmean((a - b) ** 2)))


def yearly_level(block_max, block_days):
    """구간별 최댓값에 검벨 분포를 맞춰(적률법), ALARM_YEARS년에 한 번 넘는 수준을 구한다."""
    beta = np.std(block_max, ddof=1) * np.sqrt(6) / np.pi
    mu = np.mean(block_max) - np.euler_gamma * beta
    p = 1 - min(block_days / (365 * ALARM_YEARS), 0.5)
    return float(mu - beta * np.log(-np.log(p)))


def thresholds(signals, art):
    """정상 구간들의 원신호 → 모듈별 임계값: max(최댓값 × 1.1, 1년에 한 번 수준, 최소값).

    원본은 최댓값 × 1.1만 썼다. 최댓값은 보정에 쓴 며칠에 우연히 무엇이 들어갔는지에 크게 흔들려,
    같은 냉장고도 다시 보정할 때마다 오경보율이 달라졌다."""
    scores = [sim_detect.scores(s, art) for s in signals]
    days = float(np.mean([len(next(iter(sc.values()))) for sc in scores])) / DAY
    out = {}
    for k in scores[0]:
        mx = np.array([sc[k][H:].max() for sc in scores], float)
        level = yearly_level(mx, days) if len(mx) >= MIN_BLOCKS else 0.0
        out[k] = max(float(mx.max()) * THR_MARGIN, level, THR_FLOOR.get(k, 0.0))
    return out


def defrost_cycle(states):
    """정상 운전에서 본 제상의 가장 짧은 주기(시작 → 시작)와 가장 긴 길이 [분].
    이어진 자료 한 토막에서 두 번 이상 보지 못했거나, 주기가 길이의 두 배 이하면 None이다.
    전력이 끊긴 동안 제상이 있었을 수 있는지 판단할 때 쓴다 (#190)."""
    every, length = [], []
    for s in states:
        edge = np.diff((np.asarray(s) == 2).astype(int))
        on, off = np.flatnonzero(edge == 1) + 1, np.flatnonzero(edge == -1) + 1
        every += list(np.diff(on))
        length += [int(off[off > i][0] - i) for i in on if (off > i).any()]
    if not every or not length or min(every) <= 2 * max(length):     # 너무 촘촘하면 주기로 걸러낼 수 없다
        return None
    return {"every": int(min(every)), "length": int(max(length))}


def train(tr, va, ca):
    """냉장고 한 대의 모델을 학습하고 임계값을 정한다. (아티팩트 dict, 요약 dict)

    simulation/step2_train.py의 train_one()을 옮기고 열모델과 가상 센서를 plant_models.py의 것으로 바꿨다 (#173)."""
    art, info = {}, {}
    art["power"] = sim_models.PowerState().fit(tr["W"])
    info["power_acc"] = float(np.mean([np.mean(art["power"].predict(v["W"]) == np.where(v["d"] == 1, 2, v["u"]))
                                       for v in va]))
    state = art["power"].predict(tr["W"])
    T, P, Ta = (tr[c].to_numpy(float) for c in ("T_rep", "P_rep", "Ta"))
    feats = u, d, since = sim_models.state_features(state)
    plain = PlantThermal(use_correction=False).fit(T, Ta, *feats)
    art["thermal"] = th = PlantThermal().fit(T, Ta, *feats)
    info.update(a=th.a, b=th.b, h=th.h)
    art["virtual"] = PlantVirtual().fit(P, *feats, Ta, T)
    on, off = sim_detect.switch_points(state)
    art["switch_T"] = (float(np.mean(T[on - 1])), float(np.mean(T[off - 1])))
    TP = np.column_stack([T, P])
    art["mu_TP"] = TP.mean(0)
    art["icov_TP"] = np.linalg.inv(np.cov(TP.T) + 1e-6 * np.eye(2))

    art["defrost"] = defrost_cycle([state] + [art["power"].predict(x["W"]) for x in (*va, *ca)])

    sigs = [raw_signals(v, art) for v in va]
    art["scale"] = {k: sim_detect.robust_scale(np.concatenate([s[k][H:] for s, _ in sigs])) for k in sigs[0][0]}
    art["attr_limit"] = 2.0
    art["thr"] = thresholds([s for s, _ in sigs] + [raw_signals(c, art)[0] for c in ca], art)
    info["rmse30_phys"] = float(np.mean([rmse(v["T_rep"].to_numpy(float), plain.open_loop(
        v["T_rep"].to_numpy(float), v["Ta"].to_numpy(float), e["u"], e["d"], e["since"], H)) for (_, e), v in zip(sigs, va)]))
    info["rmse30_hybrid"] = float(np.mean([rmse(v["T_rep"].to_numpy(float), e["T_sim"]) for (_, e), v in zip(sigs, va)]))
    info["virtual_mae"] = float(np.mean([np.nanmean(np.abs(s["virtual"])) for s, _ in sigs]))
    return art, info


def sim_datasets(plant_index: int, quick: bool, start_min: int = 0):
    """step1_generate.py와 같은 시드 규칙으로 냉장고 하나의 학습·검증·보정 데이터를 만든다."""
    p = sim_config.FRIDGES[plant_index]
    f = plant_index
    tr_days, va_days, ca_days = (4, 8, 4) if quick else (sim_config.TRAIN_DAYS, sim_config.VAL_DAYS, sim_config.CAL_DAYS)
    tr = sim_core.simulate(tr_days * DAY, sim_config.SEED_TRAIN + 1000 * f, p=p, start_min=start_min)
    tr["run"] = 0
    va = [sim_core.simulate(2 * DAY, sim_config.SEED_VAL * 1000 + 100 * f + r, start_min=(r * 377) % DAY, p=p)
          for r in range(va_days // 2)]
    ca = [sim_core.simulate(2 * DAY, sim_config.SEED_CAL * 1000 + 100 * f + r, start_min=(r * 377) % DAY, p=p)
          for r in range(ca_days // 2)]
    return tr, va, ca


GAP_FILL_MIN = 10   # 이 분 수까지의 결측만 메운다: T·P는 선형 보간, W·Ta는 직전 값 (더 길면 데이터를 다시 받아야 한다)


def csv_datasets(path):
    """실측 1분 CSV(`python -m detection export` 출력과 같은 열) → 학습·검증·보정 데이터.

    - P(bar)가 없는 분은 Te(증발기 온도)를 R-134a 포화압력으로 바꿔 채운다 (탐지기 binning과 같은 규칙).
    - 실측에는 정답 운전 상태(u, d)가 없다. train_one은 이를 '전력 상태 정확도' 계산에만 쓰므로,
      학습 데이터로 맞춘 전력 모델의 추정값을 넣고 정확도는 측정 불가(NaN)로 기록한다 (calibrate()).
    - 검증과 보정은 서로 겹치지 않는 날로 나눈다.
    """
    df = pd.read_csv(path)
    fill_pressure_from_te(df)
    need = {"T", "P", "W", "Ta"}
    if not need <= set(df.columns):
        raise SystemExit(f"CSV에 {sorted(need - set(df.columns))} 열이 없다 (P 대신 Te도 가능)")
    df = df.rename(columns={"T": "T_rep", "P": "P_rep"})
    for c in ("T_rep", "P_rep", "W", "Ta"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df[["T_rep", "P_rep"]] = df[["T_rep", "P_rep"]].interpolate(limit=GAP_FILL_MIN, limit_area="inside")
    # W·Ta도 T·P와 같은 한도까지만 메운다. 한도 없이 메우면 전력이 몇 시간 끊긴 구간이 평평한 값으로 학습된다.
    # 앞쪽(전력 노드가 늦게 켜진 경우)만 뒤 값으로 채운다
    df[["W", "Ta"]] = df[["W", "Ta"]].ffill(limit=GAP_FILL_MIN).bfill(limit=GAP_FILL_MIN, limit_area="outside")
    bad = df[["T_rep", "P_rep", "W", "Ta"]].isna().any(axis=1)
    if bad.any():
        raise SystemExit(f"{GAP_FILL_MIN}분 넘게 비었거나 처음·끝이 빈 행이 {int(bad.sum())}개 있다. "
                         "그 구간을 빼고 다시 내보내야 한다")
    n = len(df)
    if n < 4 * DAY:
        raise SystemExit(f"정상 운전 데이터가 최소 4일({4 * DAY}분) 필요하다 (현재 {n}분)")
    n_tr = int(n * 0.4)
    tr = df.iloc[:n_tr].reset_index(drop=True)
    tr["run"] = 0
    rest = df.iloc[n_tr:].reset_index(drop=True)
    days = [rest.iloc[i:i + DAY].reset_index(drop=True) for i in range(0, len(rest) - DAY + 1, DAY)]
    if len(days) < 2:
        raise SystemExit("검증·보정용으로 학습 뒤 최소 2일이 더 필요하다")
    if len(days) < 3:
        va, ca = days[:1], days[1:]
    else:
        va = [d for i, d in enumerate(days) if i % 3 != 2]
        ca = [d for i, d in enumerate(days) if i % 3 == 2]

    from models import PowerState    # simulation/
    ps = PowerState().fit(tr["W"])
    for d in va + ca:
        st = ps.predict(d["W"])
        d["u"] = (st == 1).astype(int)
        d["d"] = (st == 2).astype(int)
    return tr, va, ca


def calibrate(tr, va, ca, meta: dict) -> dict:
    t0 = time.time()
    art, info = train(tr, va, ca)
    if meta.get("source") == "csv":
        info["power_acc"] = float("nan")   # 실측에는 정답 운전 상태가 없다 (csv_datasets 참고)
    art["_meta"] = {**meta, "model_version": MODEL_VERSION, "info": {k: float(v) for k, v in info.items()},
                    "train_seconds": time.time() - t0}
    return art


def main(args):
    if args.sim is None and args.csv is None:
        raise SystemExit("--sim <냉장고 번호> 또는 --csv <파일> 중 하나를 지정해야 한다")
    if args.sim is not None:
        tr, va, ca = sim_datasets(args.sim, args.quick)
        meta = {"source": "sim", "plant_index": args.sim, "quick": args.quick}
    else:
        tr, va, ca = csv_datasets(args.csv)
        meta = {"source": "csv", "path": str(args.csv)}
    art = calibrate(tr, va, ca, meta)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(art, out)
    i = art["_meta"]["info"]
    cycle = art["defrost"]
    print(f"저장: {out} ({art['_meta']['train_seconds']:.0f}초)\n"
          f"  전력 상태 정확도 {'측정 불가 (실측)' if np.isnan(i['power_acc']) else format(i['power_acc'], '.3f')}, 단열 시정수 {1 / i['a']:.0f}분, 냉각 {i['b']:.3f}, 히터 {i['h']:.3f}\n"
          f"  30분 굴림 RMSE {i['rmse30_hybrid']:.3f} °C, 가상 센서 MAE {i['virtual_mae']:.3f} °C\n"
          "  제상 " + (f"주기 {cycle['every']}분, 길이 {cycle['length']}분" if cycle else
                     "주기를 알 수 없음: 전력이 끊긴 동안의 제상을 따지지 않는다"))


def load_artifact(path):
    art = joblib.load(path)
    for k in ("power", "thermal", "virtual", "scale", "thr"):
        if k not in art:
            raise ValueError(f"{path}는 탐지 아티팩트가 아니다 ({k} 없음)")
    return art


__all__ = ["calibrate", "sim_datasets", "csv_datasets", "load_artifact", "main", "np"]
