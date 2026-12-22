"""스트리밍 엔진이 배치 탐지(detection/batch.py)와 같은 결과를 내는지 확인한다.

비교 방법
- 같은 데이터 구간(공격 시작 240분 전 ~ 90분 후)을 배치와 스트리밍에 똑같이 넣는다.
- (1) 원신호: 스트리밍의 t 시점 값은 '처음 ~ t까지만 넣은 배치'의 t 시점 값과 정확히 같아야 한다 (인과적 동등).
      제상이 시작된 직후 4분은 예외다. 배치가 제상을 냉각으로 읽기 때문이다 (#173, test_defrost_onset.py).
- (2) 경보: 공격 후 첫 경보 시각이 '전체 구간 배치'와 5분 안에서 같아야 한다.
      (배치는 짧은 제상 보정에 미래 데이터를 쓰므로 완전히 같을 수는 없다. engine.py 머리말 참고)
- (3) 공격 전 구간에 경보가 없어야 한다 (배치도 없음을 함께 확인).
- (4) 복원 온도가 보고 온도보다 실제 온도에 가까워야 한다.
"""
import numpy as np
import pytest

from detection._simlib import sim_detect
from detection.batch import raw_signals
from detection.engine import FINAL_MODULES, StreamingDetector

import attacks  # simulation/ (detection._simlib가 sys.path에 넣어 둔다)
from config import FRIDGES

PRE, POST = 240, 90


def episode(kind, seed=7):
    ep = attacks.make_episode(kind, seed=seed, plant=FRIDGES[0])
    onset = int(ep["onset"].iat[0])
    return ep.iloc[onset - PRE: onset + POST].reset_index(drop=True)


def stream(art, df):
    eng = StreamingDetector(art)
    return [eng.process(i * 60_000, r.T_rep, r.P_rep, r.W, r.Ta) for i, r in enumerate(df.itertuples())]


def first_after(mask, start):
    idx = np.flatnonzero(mask[start:])
    return start + int(idx[0]) if idx.size else None


def test_signals_equal_causal_batch(art):
    df = episode("offset")
    res = stream(art, df)
    for t in list(range(35, len(df), 23)) + [len(df) - 1]:
        sig, _ = raw_signals(df.iloc[:t + 1].reset_index(drop=True), art)
        for k in ("z_T", "z_P", "maha", "virtual", "thermal", "thermal_P", "switch", "switch_P"):
            a, b = res[t].signals[k], sig[k][t]
            assert (np.isnan(a) and np.isnan(b)) or a == pytest.approx(b, abs=1e-9), f"t={t} {k}: {a} vs {b}"


@pytest.mark.parametrize("kind", ["offset", "multi", "defrost_replay", "compoff_replay"])
def test_alarm_matches_batch(art, kind):
    df = episode(kind)
    sig, _ = raw_signals(df, art)
    batch = sim_detect.alarms(sim_detect.scores(sig, art), art, FINAL_MODULES)
    res = stream(art, df)
    live = np.array([r.alarm for r in res])
    hb, hs = first_after(batch, PRE), first_after(live, PRE)
    assert hb is not None and hs is not None
    assert abs(hs - hb) <= 5
    assert not batch[:PRE].any() and not live[:PRE].any()
    starts = [e for r in res for e in r.events if e["event"] == "start"]
    assert starts and starts[0]["sensors"] in ("T", "T+P", "?")
    lab = df["label"].to_numpy().astype(bool) & live
    T_true = df["T_true"].to_numpy()
    est = np.array([r.T_est for r in res])
    assert np.nanmean(np.abs(est[lab] - T_true[lab])) < np.nanmean(np.abs(df["T_rep"].to_numpy()[lab] - T_true[lab]))


def test_missing_gap_restored_by_thermal_model(art):
    df = episode("missing")
    res = stream(art, df)
    gap = df["T_rep"].isna().to_numpy()
    assert gap.any()
    methods = {r.method for r, g in zip(res, gap) if g and not r.alarm}
    assert methods == {"gap_thermal"}
    est = np.array([r.T_est for r in res])
    assert np.nanmean(np.abs(est[gap] - df["T_true"].to_numpy()[gap])) < 0.5


def test_missing_power_is_forward_filled(art):
    df = episode("offset")
    eng = StreamingDetector(art)
    assert eng.process(0, 4.0, 3.0, None, 22.0) is None     # 전력을 한 번도 못 받았으면 결과 없음
    r = eng.process(60_000, 4.0, 3.0, df.W[0], df.Ta[0])
    assert r is not None
    r2 = eng.process(120_000, 4.0, 3.0, None, None)        # 전력 패킷 손실 → 직전 값 사용
    assert r2 is not None and eng.cols["W"][-1] == df.W[0]
