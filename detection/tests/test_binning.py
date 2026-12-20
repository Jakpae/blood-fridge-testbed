import pytest

from detection._simlib import sim_core
from detection.binning import MinuteBinner, env_pressure_bar

M = 60_000


def test_mean_and_close_with_grace():
    b = MinuteBinner(grace_ms=15_000)
    for k in range(6):
        b.add("pwr", k * 10_000, {"W": 30.0 + k, "Ta": 22.0})
        b.add("env", k * 10_000, {"T": 4.0, "P": 300.0})
    assert b.close(M + 14_000) == []                  # grace 전에는 닫지 않는다
    (ts, v), = b.close(M + 15_000)
    assert ts == 0 and v["W"] == pytest.approx(32.5) and v["P"] == pytest.approx(3.0) and v["T"] == 4.0


def test_empty_minutes_are_emitted_and_late_dropped():
    b = MinuteBinner(grace_ms=0)
    b.add("pwr", 0, {"W": 30.0, "Ta": 22.0})
    out = b.close(3 * M)
    assert [ts for ts, _ in out] == [0, M, 2 * M]
    assert out[1][1] == {"T": None, "P": None, "W": None, "Ta": None}
    b.add("env", M + 10_000, {"T": 5.0})
    assert b.late == 1


def test_te_converted_to_pressure():
    assert env_pressure_bar({"Te": -8.0}) == pytest.approx(float(sim_core.psat_r134a(-8.0)))
    assert env_pressure_bar({"P": 250.0, "Te": -8.0}) == 2.5
    assert env_pressure_bar({}) is None
