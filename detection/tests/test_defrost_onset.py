"""막 시작된 제상을 컴프레서 기동으로 읽지 않는지 확인한다 (#173의 정상 운전 오경보).

이전에는 제상의 첫 4분이 '냉각'으로 바뀌어, 제상이 시작될 때마다 switch 점수가 크게 올랐다.
"""
import copy

import numpy as np
import pytest

from detection._simlib import sim_config, sim_core
from detection.engine import MIN_DEFROST, StreamingDetector, live_states

IDLE, COOL, DEFROST = 0, 1, 2


@pytest.fixture(scope="module")
def normal():
    """제상 세 번이 든 정상 운전 하루."""
    return sim_core.simulate(sim_config.DAY, 4100, p=sim_config.FRIDGES[0])


def defrost_starts(df):
    d = df["d"].to_numpy()
    return [int(i) for i in np.flatnonzero((d[1:] == 1) & (d[:-1] == 0)) + 1]


def stream(art, df):
    eng = StreamingDetector(art)
    return [eng.process(i * 60_000, r.T_rep, r.P_rep, r.W, r.Ta) for i, r in enumerate(df.itertuples())]


def test_last_state_equals_full_batch(art, normal):
    """제상과 기동의 앞뒤에서, 그 분까지만 본 상태가 하루 전체를 본 배치와 같다."""
    W = normal["W"].to_numpy(float)
    batch = art["power"].predict(W)
    edges = np.flatnonzero(np.diff(batch)) + 1
    assert len(defrost_starts(normal)) >= 2
    for t in sorted({t for e in edges for t in range(e, min(e + MIN_DEFROST + 1, len(W)))}):
        assert live_states(art["power"], W[:t + 1])[0][-1] == batch[t], t


def test_defrost_start_is_not_a_compressor_start(art, normal):
    res = stream(art, normal)
    begins = defrost_starts(normal)
    for s in begins:
        assert res[s].state == "defrost"
        if normal["u"][s - 1] == 0:            # 정지 중에 시작한 제상
            assert np.isnan(res[s].signals["switch"])
            assert res[s].scores["switch"] == res[s - 1].scores["switch"]
    assert any(normal["u"][s - 1] == 0 for s in begins)


def test_large_inrush_keeps_the_switch_check(art, normal):
    """기동 전류가 제상 전력만큼 크면 몇 분 뒤에 기동으로 밝혀진다. 그때도 켜지기 직전 온도로 검사한다."""
    on = [i for i in np.flatnonzero(np.diff(normal["u"]) == 1) + 1
          if i > 60 and normal["d"][i - 5:i + 8].sum() == 0 and normal["u"][i:i + 4].all()][0]
    df = normal.iloc[:on + 4].copy()
    heater = float(normal["W"][normal["d"] == 1].median())
    df.loc[on:on + 1, "W"] = heater
    res = stream(art, df)
    assert [r.state for r in res[on:on + 3]] == ["defrost", "defrost", "cool"]
    got = [r.signals["switch"] for r in res[on:on + 4]]
    assert np.isnan(got[0]) and np.isnan(got[1]) and np.isnan(got[3])
    assert got[2] == pytest.approx(df["T_rep"][on - 1] - art["switch_T"][0])


def test_power_model_without_floor(art, normal):
    """def_floor가 없는 이전 아티팩트도 쓸 수 있다."""
    power = copy.copy(art["power"])
    del power.def_floor
    s = defrost_starts(normal)[0]
    assert live_states(power, normal["W"].to_numpy(float)[:s + 1])[0][-1] == DEFROST
