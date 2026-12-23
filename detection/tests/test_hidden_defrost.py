"""전력이 끊긴 동안 제상이 시작돼도 위변조로 읽지 않는지, 그 허용을 공격에 쓸 수 없는지 확인한다 (#190).

제상 중에는 압력이 올라간다. 제상인 줄 모르면 온도를 실제보다 높게 추정해서 정상 온도를 '낮춰 말한 값'으로 읽었다.
"""
import json

import numpy as np
import pytest

from detection.calibrate import defrost_cycle
from detection.engine import StreamingDetector, defrost_paths, live_states
from emulator.scenario import build_scenario

IDLE, COOL, DEFROST = 0, 1, 2
ON = 120        # 이 시나리오에서 첫 제상이 시작되는 분. 10분 이어진다


def run(art, df, gap, eng=None):
    eng = eng or StreamingDetector(art)
    res = [eng.process(i * 60_000, r.T_rep, r.P_rep, *((None, None) if gap[0] <= i < gap[1] else (r.W, r.Ta)))
           for i, r in enumerate(df.itertuples())]
    return eng, [(r.index, e["module"]) for r in res for e in r.events if e["event"] == "start"]


def test_defrost_cycle(art):
    day = np.zeros(1440, int)
    day[100:110] = day[580:592] = DEFROST
    assert defrost_cycle([day, day[:300]]) == {"every": 480, "length": 12}
    assert defrost_cycle([day[:300]]) is None              # 한 번만 보면 주기를 알 수 없다
    assert art["defrost"] == {"every": 480, "length": 10}  # simulation/config.py의 값


@pytest.mark.parametrize("gap", [(100, 130), (110, 230), (118, 126), (125, 140), (115, 121)])
@pytest.mark.parametrize("seed", [5, 6])
def test_defrost_hidden_by_power_gap_is_not_an_alarm(art, seed, gap):
    """제상이 두절 안에 있을 때, 두절이 제상 중에 끝날 때, 두절이 제상 중에 시작될 때."""
    df = build_scenario(max(gap[1], ON + 10) + 30, seed=seed)
    assert df["d"].iloc[ON - 1:ON + 11].tolist() == [0] + [1] * 10 + [0]
    assert run(art, df, gap)[1] == []


def test_old_artifact_still_runs(art):
    """제상 주기가 없는 이전 아티팩트는 숨은 제상을 따지지 않는다. 이때는 #190의 오경보가 그대로 난다."""
    old = {k: v for k, v in art.items() if k != "defrost"}
    assert {m for _, m in run(old, build_scenario(170, seed=5), (100, 130))[1]} == {"virtual_pt"}


def test_defrost_cut_by_gap_is_not_read_as_inrush(art):
    """두절에 가려 3분만 보인 제상을 '짧으니 기동 전류'로 바꾸지 않는다. 가려지지 않은 짧은 기동 전류는 그대로 냉각이다."""
    df = build_scenario(170, seed=5)
    W = df["W"].to_numpy(float).copy()
    miss = np.zeros(len(W), bool)
    miss[ON - 5:ON + 7] = True
    W[miss] = W[ON - 6]
    state, _ = live_states(art["power"], W, miss)
    assert (state[ON + 7:ON + 10] == DEFROST).all() and state[ON + 10] != DEFROST
    assert (live_states(art["power"], W)[0][ON + 7:ON + 10] == COOL).all()


def test_defrost_paths():
    def paths(state, lo, hi):
        miss = np.zeros(len(state), bool)
        miss[lo:hi] = True
        return defrost_paths(np.array(state), miss, 10, 5)

    seen, guess = paths([IDLE] * 40, 20, 40)               # 아직 끝나지 않은 두절: 추측일 뿐이다
    assert not seen and any((x[-3:] == DEFROST).all() and x[-4] != DEFROST for x in guess)
    assert max((x == DEFROST).sum() for x in guess) == 10  # 정상 운전에서 본 길이를 넘지 않는다
    assert all((x[:20] == IDLE).all() for x in guess)      # 전력을 받은 분은 바꾸지 않는다
    seen, guess = paths([IDLE] * 30 + [DEFROST] * 4, 20, 30)   # 두절 뒤에 제상이 보인다: 있었던 것은 확실하다
    assert seen and not guess
    assert paths([IDLE] * 40, 20, 24) == ([], [])          # 짧고 앞뒤가 같으면 상태를 안다
    assert paths([IDLE] * 40, 10, 30) == ([], [])          # 끝난 지 오래인 두절


def test_hidden_defrost_is_allowed_once_per_cycle(art):
    eng = StreamingDetector(art)
    state, miss = np.zeros(1000, int), np.ones(1000, bool)
    miss[:300] = False
    state[250:260] = DEFROST                               # 마지막으로 본 제상
    ok = []
    for t in range(300, 1000):
        eng.count = t
        if eng._defrost_due(state[:t + 1], miss[:t + 1], t):
            ok.append(t)
    first = 259 + 432 - 10                                 # 주기 480분의 90%에서 제상 길이를 뺀 만큼 지난 뒤
    assert ok == list(range(first, first + 15))            # 제상 10분과 지연값 5분 동안만. 다음 주기 전에는 다시 인정하지 않는다


@pytest.mark.parametrize("low", [0.6, 1.0])
def test_attacker_cannot_hide_behind_possible_defrost(art, low):
    """제상 때가 된 순간에 전력을 막고 온도를 낮춰 말해도 잡는다. (제한이 없으면 두절 내내 넘어갈 수 있다)"""
    df = build_scenario(900, seed=8)
    df.loc[580:, "T_rep"] -= low                           # 다음 제상은 600분
    hits = [i for i, _ in run(art, df.iloc[:700], (580, 900))[1]]
    assert hits and 580 <= hits[0] <= 640


def test_state_roundtrip_keeps_hidden_defrost(art):
    df = build_scenario(170, seed=5)
    whole, _ = run(art, df, (100, 130))
    first, _ = run(art, df.iloc[:124], (100, 130))
    assert first.hidden_defrost is not None
    again = StreamingDetector(art)
    again.load_state(json.loads(json.dumps(first.state_dict())))
    for i, r in enumerate(df.itertuples()):
        if i >= 124:
            again.process(i * 60_000, r.T_rep, r.P_rep, *((None, None) if i < 130 else (r.W, r.Ta)))
    assert json.dumps(again.state_dict()) == json.dumps(whole.state_dict())
    old = first.state_dict()
    del old["hidden_defrost"]                              # #190 이전에 저장한 상태
    again.load_state(old)
    assert again.hidden_defrost is None
