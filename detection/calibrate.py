"""학습(보정) 아티팩트 만들기. simulation/step2_train.py의 train_one()을 그대로 쓴다.

두 가지 입력을 지원한다.
1) --sim: simulation 물리 모델로 정상 운전 데이터를 만들어 학습한다 (에뮬레이터와 짝을 맞출 때).
   - --quick: 학습 4일, 검증 2일×4, 보정 2일×2 (약 20초)
   - 기본: step1_generate.py와 같은 분량 (학습 10일, 검증 2일×15, 보정 2일×10, 약 2~3분)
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

from ._simlib import sim_config, sim_core
from .binning import fill_pressure_from_te

DAY = sim_config.DAY


def _train_one():
    import step2_train   # simulation/ (sys.path는 _simlib가 잡아 둔다)
    return step2_train.train_one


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
    art, info = _train_one()(tr, va, ca)
    if meta.get("source") == "csv":
        info["power_acc"] = float("nan")   # 실측에는 정답 운전 상태가 없다 (csv_datasets 참고)
    art["_meta"] = {**meta, "info": {k: float(v) for k, v in info.items()}, "train_seconds": time.time() - t0}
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
    print(f"저장: {out} ({art['_meta']['train_seconds']:.0f}초)\n"
          f"  전력 상태 정확도 {'측정 불가 (실측)' if np.isnan(i['power_acc']) else format(i['power_acc'], '.3f')}, 단열 시정수 {1 / i['a']:.0f}분, 냉각 {i['b']:.3f}, 히터 {i['h']:.3f}\n"
          f"  30분 굴림 RMSE {i['rmse30_hybrid']:.3f} °C, 가상 센서 MAE {i['virtual_mae']:.3f} °C")


def load_artifact(path):
    art = joblib.load(path)
    for k in ("power", "thermal", "virtual", "scale", "thr"):
        if k not in art:
            raise ValueError(f"{path}는 탐지 아티팩트가 아니다 ({k} 없음)")
    return art


__all__ = ["calibrate", "sim_datasets", "csv_datasets", "load_artifact", "main", "np"]
