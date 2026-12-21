"""전력이 빠진 동안의 운전 상태를 '모름'으로 다루는지 확인한다 (#120 리뷰에서 찾은 오경보).

이전에는 빠진 분을 직전 상태(예: 정지)로 보았다. 그래서 두절 중에 컴프레서가 돌면 열모델이 온도 하강을
설명하지 못해 오경보가 나고, 그 경보가 이어지는 동안 시작된 공격은 새 경보로 잡히지 않았다.
"""
import json

import numpy as np
import pytest

from detection.engine import HIDDEN_CYCLE_MIN, StreamingDetector, StateMismatch, possible_states
from detection.tests.test_engine_regression import PRE, episode

IDLE, COOL, DEFROST = 0, 1, 2


def run(art, df, blocked):
    eng = StreamingDetector(art)
    return [eng.process(i * 60_000, r.T_rep, r.P_rep, None if blocked[i] else r.W, None if blocked[i] else r.Ta)
            for i, r in enumerate(df.itertuples())]


def starts(res):
    return [(r.index, e["module"]) for r in res for e in r.events if e["event"] == "start"]


@pytest.mark.parametrize("left,right,length,cold,warm", [
    (IDLE, IDLE, HIDDEN_CYCLE_MIN - 1, IDLE, IDLE),       # 짧고 앞뒤가 같다: 상태를 안다
    (COOL, COOL, HIDDEN_CYCLE_MIN - 1, COOL, COOL),
    (IDLE, IDLE, HIDDEN_CYCLE_MIN, COOL, IDLE),           # 한 주기가 숨을 수 있다
    (IDLE, COOL, 1, COOL, IDLE),                          # 언제 켜졌는지 모른다
    (COOL, None, 1, COOL, IDLE),                          # 아직 끝나지 않은 두절
    (DEFROST, IDLE, 3, COOL, DEFROST),
    (IDLE, DEFROST, 3, COOL, DEFROST),
])
def test_possible_states(left, right, length, cold, warm):
    tail = [] if right is None else [right] * 3
    state = np.array([left] * 3 + [left] * length + tail)      # 빠진 분은 직전 상태로 채워져 들어온다
    miss = np.zeros(len(state), bool)
    miss[3:3 + length] = True
    a, b = possible_states(state, miss)
    assert (a[miss] == cold).all() and (b[miss] == warm).all()
    assert (a[~miss] == state[~miss]).all() and (b[~miss] == state[~miss]).all()


def test_cooling_hidden_by_power_gap_is_not_an_alarm(art):
    """정지 중에 끊기고, 끊긴 사이에 냉각이 한 번 지나간 뒤 정지 상태로 돌아온다."""
    df = episode("offset").iloc[:PRE].reset_index(drop=True)
    state = art["power"].predict(df["W"])
    on = [i for i in np.flatnonzero(np.diff(state) == 1) + 1 if 60 <= i <= PRE - 60 and state[i] == COOL][0]
    off = on + int(np.argmax(state[on:] != COOL))
    blocked = np.zeros(PRE, bool)
    blocked[on - 3:off + 3] = True
    assert state[on - 4] == IDLE and state[off + 3] == IDLE
    res = run(art, df, blocked)
    assert starts(res) == []
    assert all(np.isfinite(r.T_est) for r in res)


@pytest.mark.parametrize("kind", ["defrost_replay", "compoff_replay"])
def test_blocking_some_power_messages_does_not_hide_attack(art, kind):
    """power_lost(연속 5분, 또는 최근 30분의 절반)가 울리지 않게 10분마다 4분씩 전력을 막아도 온도·압력 동시 위조를 잡는다."""
    df = episode(kind)
    minute = np.arange(len(df))
    hits = [i for i, _ in starts(run(art, df, (minute >= PRE) & (minute % 10 < 4)))]
    assert hits and PRE <= hits[0] <= PRE + 45


def test_state_from_previous_version_is_accepted(art):
    df = episode("offset")
    eng = StreamingDetector(art)
    for i, r in enumerate(df.iloc[:40].itertuples()):
        eng.process(i * 60_000, r.T_rep, r.P_rep, r.W, r.Ta)
    old = eng.state_dict()
    old["version"] = 1
    del old["cols"]["W_miss"]
    new = StreamingDetector(art)
    new.load_state(old)
    assert json.dumps(new.state_dict()) == json.dumps(eng.state_dict())   # NaN도 같은 글자로 비교된다
    assert "W_miss" not in old["cols"]
    old["version"] = 3
    with pytest.raises(StateMismatch):
        new.load_state(old)
