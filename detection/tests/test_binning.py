import pytest

from detection._simlib import sim_core
from detection.binning import GRACE_MS, MinuteBinner, env_pressure_bar

M = 60_000


def test_mean_and_close_with_grace():
    b = MinuteBinner(GRACE_MS)
    for k in range(6):
        b.add("pwr", k * 10_000, {"W": 30.0 + k, "Ta": 22.0})
        if k < 5:
            b.add("env", k * 10_000, {"T": 4.0, "P": 300.0})   # env의 마지막 표본이 오지 않는다
    assert b.close(M + 89_000) == []                  # grace 전에는 닫지 않는다
    (ts, v), = b.close(M + 90_000)
    assert ts == 0 and v["W"] == pytest.approx(32.5) and v["P"] == pytest.approx(3.0) and v["T"] == 4.0


def test_empty_minutes_are_emitted_and_late_dropped():
    b = MinuteBinner(grace_ms=0)
    b.add("pwr", 0, {"W": 30.0, "Ta": 22.0})
    out = b.close(3 * M)
    assert [ts for ts, _ in out] == [0, M, 2 * M]
    assert out[1][1] == {"T": None, "P": None, "W": None, "Ta": None}
    b.add("env", M + 10_000, {"T": 5.0})
    assert b.late == 1


def test_closes_as_soon_as_no_more_samples_can_come():
    """두 노드의 마지막 표본(:50)이나 그 뒤 표본이 왔으면 grace를 기다리지 않는다 (규약 v1.5, #154)."""
    b = MinuteBinner(GRACE_MS)
    for k in range(6):
        b.add("pwr", k * 10_000, {"W": 30.0, "Ta": 22.0})
    assert b.close(M + 5_000) == []                   # env를 기다린다
    b.add("env", 50_000, {"T": 4.0})
    assert b.close(M - 1) == []                       # 표본이 다 와도 분이 끝나기 전에는 닫지 않는다
    assert [ts for ts, _ in b.close(M)] == [0]
    b.add("pwr", M + 50_000, {"W": 30.0, "Ta": 22.0})
    b.add("env", 2 * M, {"T": 5.0})                   # 1분째 env는 모두 잃었다. 순서가 지나갔으니 더 오지 않는다
    (ts, v), = b.close(2 * M + 1_000)
    assert ts == M and v["T"] is None and v["W"] == 30.0
    b.add("env", M + 50_000, {"T": 5.0})              # 이미 닫힌 분은 다시 열지 않는다
    assert b.late == 1


def test_te_converted_to_pressure():
    assert env_pressure_bar({"Te": -8.0}) == pytest.approx(float(sim_core.psat_r134a(-8.0)))
    assert env_pressure_bar({"P": 250.0, "Te": -8.0}) == 2.5
    assert env_pressure_bar({}) is None
