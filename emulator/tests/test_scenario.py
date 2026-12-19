"""에뮬레이터 시나리오가 simulation/attacks.py의 make_episode()와 같은 값을 내는지 확인한다."""
import numpy as np
import pandas as pd
import pytest

from emulator._simlib import ATTACKS, DAY, FRIDGES, PLANT, sim_attacks
from emulator.scenario import AttackSpec, build_scenario

N = 2 * DAY


def episode_via_emulator(kind, seed, plant=PLANT):
    """make_episode()와 같은 순서로 난수를 뽑아 에뮬레이터 시나리오를 만든다."""
    rng = np.random.default_rng(seed)
    dur = int(rng.integers(180, 361))
    start = N - dur
    start_min = int(rng.integers(0, DAY))
    if kind == "missing":
        # make_episode는 simulate 후 g0, glen을 뽑는다. simulate는 별도 rng라 순서만 맞추면 된다.
        g0 = int(rng.integers(DAY + 200, N - 200))
        glen = int(rng.integers(30, 121))
        spec = AttackSpec("missing", g0, glen)
    else:
        spec = AttackSpec(kind, start)
    return build_scenario(N, seed + 100_000, plant=plant, start_min=start_min, attack=spec, rng=rng)


@pytest.mark.parametrize("kind", list(ATTACKS))
def test_matches_make_episode(kind):
    seed, plant = 1234, FRIDGES[3]
    ref = sim_attacks.make_episode(kind, seed, plant=plant)
    emu = episode_via_emulator(kind, seed, plant=plant)
    for col in ("T_true", "T_rep", "P_rep", "W", "Ta", "u", "d", "door", "label"):
        np.testing.assert_allclose(emu[col].to_numpy(float), ref[col].to_numpy(float), equal_nan=True,
                                   err_msg=f"{kind}: {col}")


def test_no_attack_has_no_labels():
    df = build_scenario(600, seed=1)
    assert df["label"].sum() == 0 and df["attack"].isna().all()


def test_attack_window_and_name():
    df = build_scenario(600, seed=1, attack=AttackSpec("offset", 100, 50))
    assert df.loc[100:149, "attack"].eq("offset").all()
    assert df.loc[:99, "attack"].isna().all() and df.loc[150:, "attack"].isna().all()
    base = build_scenario(600, seed=1)
    np.testing.assert_allclose(df["T_rep"][100:150], base["T_rep"][100:150] - 1.5)
    np.testing.assert_allclose(df["T_rep"][150:], base["T_rep"][150:])


def test_actuation_attack_runs_to_end():
    df = build_scenario(600, seed=1, attack=AttackSpec("defrost_freeze", 300, 30))
    assert df.loc[300:, "attack"].eq("defrost_freeze").all()
    assert (df.loc[300:, "d"] == 1).all()


def test_validation():
    with pytest.raises(ValueError):
        build_scenario(600, seed=1, attack=AttackSpec("nope", 100))
    with pytest.raises(ValueError):
        build_scenario(2000, seed=1, attack=AttackSpec("defrost_replay", 500))
    with pytest.raises(ValueError):
        build_scenario(600, seed=1, attack=AttackSpec("offset", 600))
