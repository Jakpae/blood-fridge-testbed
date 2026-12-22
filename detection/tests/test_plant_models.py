"""고친 열모델과 가상 센서 (#173): 두 분의 상태를 쓰는지, 원본의 오류가 없어졌는지, 이전 아티팩트도 도는지 확인한다."""
import numpy as np
import pytest

from detection._simlib import sim_core, sim_detect, sim_models
from detection.batch import raw_signals
from detection.calibrate import MODEL_VERSION, sim_datasets
from detection.engine import StreamingDetector
from detection.plant_models import possible_pressures
from detection.tests.test_engine_regression import episode, stream


@pytest.fixture(scope="module")
def normal(art):
    """학습에 쓰지 않은 정상 운전 4일과, 전력으로 본 운전 상태."""
    df = sim_core.simulate(4 * 1440, 987)
    return df, sim_models.state_features(art["power"].predict(df["W"]))


@pytest.fixture(scope="module")
def legacy(art):
    """이전 형식의 아티팩트: simulation/의 모델을 담고 있다. 임계값은 시험에 쓰지 않는다."""
    tr, _, _ = sim_datasets(0, quick=True)
    feats = sim_models.state_features(art["power"].predict(tr["W"]))
    T, P, Ta = (tr[c].to_numpy(float) for c in ("T_rep", "P_rep", "Ta"))
    old = {k: v for k, v in art.items() if k != "_meta"}
    return {**old, "thermal": sim_models.ThermalModel().fit(T, Ta, *feats),
            "virtual": sim_models.VirtualTemp().fit(P, *feats, T)}


def one_minute_error(model, df, feats, long_cooling):
    """냉각이 8분 넘게 이어지는 분에서, 한 분 뒤 온도 변화의 예측 오차 평균."""
    T, Ta = df["T_true"].to_numpy(float), df["Ta"].to_numpy(float)
    i = np.flatnonzero(long_cooling[:-1])
    now, nxt = tuple(x[i] for x in feats), tuple(x[i + 1] for x in feats)
    extra = {"nxt": nxt} if getattr(model, "uses_next", False) else {}
    return float(np.mean(model.step(T[i], Ta[i], *now, **extra) - T[i + 1]))


def test_long_cooling_after_defrost_is_predicted(art, legacy, normal):
    """원본은 냉각이 길어지면 '덜 식는다'고 예측했다. 다음 분에도 냉각하는 분만 본다."""
    df, feats = normal
    u, _, since = feats
    keep_cooling = (u > 0) & (since >= 7) & (np.r_[u[1:], 0] > 0)
    assert keep_cooling.sum() > 30
    assert one_minute_error(legacy["thermal"], df, feats, keep_cooling) > 0.05
    assert abs(one_minute_error(art["thermal"], df, feats, keep_cooling)) < 0.03


def test_thermal_step_uses_next_state(art):
    th, one = art["thermal"], np.array([1.0])
    T, Ta, zero = np.array([4.2]), np.array([22.0]), np.array([0.0])
    cooling, stopping = (th.step(T, Ta, one, zero, 5 * one, nxt=n)[0]
                         for n in ((one, zero, 6 * one), (zero, zero, zero)))
    assert stopping - cooling > 0.05


def test_rollout_and_open_loop_agree(art, normal):
    df, feats = normal
    T, Ta = df["T_rep"].to_numpy(float), df["Ta"].to_numpy(float)
    out = art["thermal"].open_loop(T, Ta, *feats, 30)
    assert np.isnan(out[:30]).all()
    s = slice(100, 131)
    assert art["thermal"].rollout(T[100], Ta[s], *(x[s] for x in feats))[-1] == pytest.approx(out[130], abs=1e-9)


def test_virtual_sensor_is_not_biased_by_ambient(art, legacy):
    """추운 날(주변 온도 약 17~19 °C)에도 한쪽으로 치우치지 않는다."""
    df = sim_core.simulate(3 * 1440, 55)
    cold = df["Ta"].to_numpy() < 20
    new, old = (np.nanmean(raw_signals(df, a)[0]["virtual"][cold]) for a in (art, legacy))
    assert cold.sum() > 500 and abs(new) < 0.05 and abs(new) < abs(old)


def test_missing_pressure_is_not_estimated_and_does_not_spread(art, normal):
    """압력이 빠진 분만 NaN이다. 이어지는 분은 남은 압력으로 추정하고, 값이 크게 달라지지 않는다."""
    df, feats = normal
    P, Ta = df["P_rep"].to_numpy(float), df["Ta"].to_numpy(float)
    full = art["virtual"].predict(P, *feats, Ta)
    lost = np.arange(len(P)) % 10 == 5
    some = art["virtual"].predict(np.where(lost, np.nan, P), *feats, Ta)
    assert np.isnan(some[lost]).all() and np.isfinite(some[~lost]).all()
    assert np.mean(np.abs(some - full)[~lost]) < 0.05
    assert np.isnan(art["virtual"].predict(np.full(8, np.nan), *(x[:8] for x in feats), Ta[:8])).all()


def test_possible_pressures():
    n, same = np.nan, [np.zeros(8, int)]
    paths = {tuple(p) for p in possible_pressures([1, 1, 1, n, n, 3, 3], same, 5, 5)}
    assert paths == {(1, 1, 1, 1, 1, 3, 3), (1, 1, 1, 1, 3, 3, 3), (1, 1, 1, 3, 3, 3, 3)}
    assert len(possible_pressures([1, n, 1, n, 1, 1, 1], same, 5, 5)) == 4        # 두 번 끊기면 조합을 모두 본다
    assert possible_pressures([1, 1, 1, 1, 1, 1, n], same, 5, 5) == []            # 지금 압력이 없다
    assert possible_pressures([1, n, n, n, n, n, 1, 1], same, 5, 5) == []         # 그 사이에 한 주기가 숨을 수 있다
    assert possible_pressures([n, n, 1, 1, 1, 1, 1], same, 5, 5) == []            # 앞값을 모른다
    stop = same + [np.array([1, 1, 1, 1, 0, 0, 0])]
    assert possible_pressures([3, 2, n, n, 3, 3, 3], stop, 5, 5) == []            # 그 사이에 운전 상태가 바뀌었을 수 있다


def test_burst_loss_does_not_raise_alarms(art, normal):
    """온도·압력이 2분씩 자주 끊겨도, 그 사이 압축기가 켜지고 꺼진 것을 이상으로 보지 않는다."""
    df = normal[0].iloc[:1440]
    rng = np.random.default_rng(0)
    lost = np.zeros(len(df) + 1, bool)
    lost[(at := rng.choice(len(df), 150, False))] = lost[at + 1] = True
    eng = StreamingDetector(art)
    res = [eng.process(i * 60_000, np.nan if lost[i] else r.T_rep, np.nan if lost[i] else r.P_rep, r.W, r.Ta)
           for i, r in enumerate(df.itertuples())]
    assert [e["module"] for r in res for e in r.events if e["event"] == "start"] == []


def test_long_power_outage_does_not_build_up_score(art, normal):
    """전력이 3시간씩 끊겨도, 가능한 범위를 살짝 벗어난 분만 쌓여 virtual 경보가 나지는 않는다.
    고치기 전에는 같은 자료에서 임계값을 넘었다."""
    df = normal[0].iloc[:1440]
    out = (np.arange(len(df)) % 360) >= 180
    eng = StreamingDetector(art)
    top = max(eng.process(i * 60_000, r.T_rep, r.P_rep, np.nan if out[i] else r.W, np.nan if out[i] else r.Ta)
              .scores["virtual"] for i, r in enumerate(df.itertuples()))
    assert top < art["thr"]["virtual"]


def test_power_missing_in_current_minute_is_unknown_state(art, normal):
    """새 열모델은 지금 분의 상태도 쓴다. 지금 분의 전력만 빠져도 직전 상태(정지)로 단정하지 않는다.
    켜졌을 수도, 아닐 수도 있으므로 가능한 범위 안이면 판단을 미루고(NaN), 밖이면 벗어난 만큼만 센다."""
    df, (u, _, _) = normal
    unknown = []
    for on in [i for i in np.flatnonzero(np.diff(u) == 1) + 1 if i > 60][:4]:
        eng, known = StreamingDetector(art), StreamingDetector(art)
        for i, r in enumerate(df.iloc[on - 40:on].itertuples()):
            eng.process(i * 60_000, r.T_rep, r.P_rep, r.W, r.Ta)
        known.load_state(eng.state_dict())
        r = df.iloc[on]
        a = known.process(40 * 60_000, r.T_rep, r.P_rep, r.W, r.Ta).signals["thermal"]
        b = eng.process(40 * 60_000, r.T_rep, r.P_rep, np.nan, np.nan).signals["thermal"]
        assert np.isfinite(a) and (np.isnan(b) or abs(b) <= abs(a) + 1e-9)
        unknown.append(np.isnan(b))
    assert any(unknown)


def test_short_power_block_does_not_lower_score(art):
    """상태가 바뀌는 순간만 4분 막아 power_lost를 피하면서 virtual 점수를 깎을 수는 없다."""
    df = episode("drift").iloc[:300].reset_index(drop=True)
    _, _, since = sim_models.state_features(art["power"].predict(df["W"]))
    change = [i for i in np.flatnonzero(since == 0) if i > 60][0]
    eng = StreamingDetector(art)
    score = []
    for i, r in enumerate(df.iloc[:change + 2].itertuples()):
        gone = i >= change - 2
        if i == change - 2:
            eng.cusum["virtual"] = (0.0, 20.0)
        res = eng.process(i * 60_000, r.T_rep, r.P_rep, np.nan if gone else r.W, np.nan if gone else r.Ta)
        score.append(res.scores["virtual"])
    held = [np.isnan(s) for s in list(eng.sig_hist["virtual"])[-4:]]
    assert any(held) and score[-1] >= 20.0 - (4 - sum(held)) * 1.0 - 1e-9


def test_estimate_survives_missing_pressure_during_alarm(art):
    """경보 중에 온도·압력이 빠져도 복원 온도는 열모델로 이어진다."""
    df = episode("offset")
    eng = StreamingDetector(art)
    res = []
    for i, r in enumerate(df.itertuples()):
        gone = bool(res) and res[-1].alarm and i % 3 == 0
        res.append(eng.process(i * 60_000, np.nan if gone else r.T_rep, np.nan if gone else r.P_rep, r.W, r.Ta))
    assert any(r.alarm and np.isnan(r.T_rep) for r in res)
    assert all(np.isfinite(r.T_est) for r in res if r.alarm)


def test_thresholds_are_positive_and_versioned(art):
    assert all(v > 0 for v in art["thr"].values())      # 정상 자료의 점수가 모두 0이어도 임계값은 0이 아니다
    assert art["_meta"]["model_version"] == MODEL_VERSION


def test_legacy_artifact_still_runs_and_matches_original(legacy):
    """simulation/의 모델을 담은 이전 아티팩트는 원본 배치 계산과 같은 값을 낸다."""
    df = episode("offset").iloc[:120].reset_index(drop=True)
    res = stream(legacy, df)
    for t in (31, 77, 119):
        sig, _ = sim_detect.raw_signals(df.iloc[:t + 1].reset_index(drop=True), legacy)
        for k in ("virtual", "thermal", "thermal_P"):
            assert res[t].signals[k] == pytest.approx(sig[k][t], abs=1e-9), (t, k)
    assert not StreamingDetector(legacy).two_minutes
