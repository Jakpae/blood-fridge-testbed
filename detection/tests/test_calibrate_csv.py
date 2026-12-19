"""실측 CSV 보정 경로 (#17 리뷰): 정답 운전 상태(u, d) 없이 학습하고, 저장한 아티팩트로 탐지기를 돌린다."""
import argparse

import joblib
import numpy as np
import pandas as pd

from detection import calibrate
from detection.engine import StreamingDetector
from emulator._simlib import sim_core
from emulator.scenario import build_scenario

DAY = 1440


def _export_like_csv(path, days=4.2):
    """`detection export`와 같은 열(ts, W, Ta, T, Te, P)만 남긴 정상 운전 데이터."""
    df = build_scenario(int(days * DAY), seed=11)
    te = sim_core.tsat_r134a(df["P_rep"].to_numpy(float))
    out = pd.DataFrame({"ts": df["minute"] * 60_000, "W": df["W"], "Ta": df["Ta"], "T": df["T_rep"], "Te": te,
                        "P": np.nan})
    out.loc[100:102, "T"] = np.nan          # 짧은 결측 (보간 대상)
    out.loc[2000:2003, "W"] = np.nan        # 전력 결측 (직전 값 유지)
    out.loc[3000:3500, "P"] = df["P_rep"][3000:3501]   # 압력 센서가 있는 분과 Te만 있는 분이 섞임
    out.to_csv(path, index=False)
    return df


def test_csv_datasets_disjoint_and_labels(tmp_path):
    _export_like_csv(tmp_path / "n.csv")
    tr, va, ca = calibrate.csv_datasets(tmp_path / "n.csv")
    assert not tr[["T_rep", "P_rep", "W", "Ta"]].isna().any().any()
    assert all({"u", "d"} <= set(d.columns) for d in va + ca)
    # 검증과 보정이 같은 날을 쓰지 않는다
    key = lambda d: int(d["ts"].iloc[0])
    assert not ({key(d) for d in va} & {key(d) for d in ca})
    assert va and ca


def test_csv_calibrate_save_reload_and_run(tmp_path):
    df = _export_like_csv(tmp_path / "n.csv")
    out = tmp_path / "art.joblib"
    calibrate.main(argparse.Namespace(sim=None, csv=tmp_path / "n.csv", quick=False, out=out))
    art = joblib.load(out)
    assert np.isnan(art["_meta"]["info"]["power_acc"]) and art["_meta"]["source"] == "csv"
    det = StreamingDetector(art)
    for k in range(120):
        r = df.iloc[k]
        res = det.process(int(r["minute"]) * 60_000, float(r["T_rep"]), float(r["P_rep"]), float(r["W"]), float(r["Ta"]))
    assert res is not None and np.isfinite(res.T_est)
