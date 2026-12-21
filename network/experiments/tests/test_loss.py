"""EXP-B의 대응 표본, 집계 분모, 신선도와 실시간 실행 경계를 검사한다."""
import asyncio
import os
import secrets
import shutil
from contextlib import ExitStack, contextmanager
from types import SimpleNamespace

import numpy as np
import pytest

from emulator.envelope import seal
from network.experiments import live_loss, loss, runtime
from network.experiments.__main__ import main


def test_paired_masks_and_yaml():
    cases = loss.cases("replay", loss.TARGETS, loss.RATES)
    assert len(cases) == 10
    previous = None
    for env, both in zip(cases[::2], cases[1::2]):
        mask = loss.keep_mask(123, 330, env)
        assert mask.shape == (2, 330, 6)
        assert mask[1].all()
        assert np.array_equal(mask[0], loss.keep_mask(123, 330, both)[0])
        if previous is not None:
            assert np.all(mask <= previous)
            assert mask.sum() < previous.sum()
        previous = mask
    assert not np.array_equal(previous, loss.keep_mask(124, 330, env))
    assert [case.scenario for case in loss.cases("live", ["env_only"], loss.RATES)] == [
        "B-00", "B-01", "B-02", "B-03", "B-04"]
    assert loss.cases("live", ["both"], [5])[0].scenario == "B-07"
    assert [(c.profile.delay_ms, c.profile.jitter_ms) for c in loss.cases("edge", (), ())] == [
        (5000, 1000), (20000, 5000), (35000, 2000)]


@pytest.mark.parametrize("kind", loss.CORE)
def test_physical_episode_and_complete_minute_loss(kind):
    data = loss.trajectory(kind, 2026)
    assert len(data) == 330 and data.attack.isna().sum() == 240
    assert (data.attack.iloc[240:] == kind).all()
    values, codes = loss.ideal_trace(data.head(3), 2026)
    assert (codes == "ok").all()
    usable = codes == "ok"
    usable[0, 1] = usable[1, 2] = False
    usable[0, 2, :-1] = False
    means = loss.replay_input(values, usable)
    assert means.iloc[0].notna().all()
    assert means.iloc[1].isna().tolist() == [True, True, False, False]
    assert means.iloc[2].isna().tolist() == [False, False, True, True]
    assert means.at[2, "T"] == values[0, 2, -1]["T"]


def test_interp_averages_only_received_ticks_per_channel():
    data = loss.trajectory("multi", 2026).head(8)
    values, codes = loss.ideal_trace(data, 2026, "interp", 1)
    usable = codes == "ok"
    full = loss.replay_input(values, usable)
    # 가상 노드가 각 표본을 전송 단위로 반올림하기 전의 분 평균과 비교한다.
    for field, original, tol in (("T", "T_rep", .005), ("P", "P_rep", .0005),
                                 ("W", "W", .05), ("Ta", "Ta", .005)):
        np.testing.assert_allclose(full[field], data[original], atol=tol)
    usable[0, :, [0, 2, 5]] = False
    usable[1, :, [1, 3, 4, 5]] = False
    partial = loss.replay_input(values, usable)
    for minute in range(len(data)):
        env = values[0, minute, [1, 3, 4]]
        pwr = values[1, minute, [0, 2]]
        assert partial.at[minute, "T"] == pytest.approx(sum(v["T"] for v in env) / 3)
        assert partial.at[minute, "P"] == pytest.approx(sum(v["P"] for v in env) / 300)
        assert partial.at[minute, "W"] == pytest.approx(sum(v["W"] for v in pwr) / 2)
        assert partial.at[minute, "Ta"] == pytest.approx(sum(v["Ta"] for v in pwr) / 2)
    assert (partial["T"] - full["T"]).abs().max() > .01
    usable[:, [0, 3, -1]] = False
    empty = loss.replay_input(values, usable)
    assert len(empty) == len(data) and empty.iloc[[0, 3, -1]].isna().all().all()


def test_burst_length_pairing_and_rate():
    profiles = loss.cases("replay", loss.TARGETS, loss.RATES, "interp", 1, (12,))
    previous = None
    for env, both in zip(profiles[::2], profiles[1::2]):
        mask = loss.keep_mask(2026, 330, both)
        one = loss.keep_mask(2026, 330, env)
        assert np.array_equal(one[0], mask[0]) and one[1].all()
        assert np.array_equal(mask, loss.keep_mask(2026, 330, both))
        if previous is not None:
            assert np.all(mask <= previous)
        for channel in mask.reshape(2, -1):
            edges = np.flatnonzero(np.diff(np.r_[True, channel, True]))
            assert np.all(edges[1::2] - edges[::2] == 12)
            assert abs((~channel).mean() - both.profile.loss_pct / 100) < 12 / len(channel)
        previous = mask
    assert not np.array_equal(mask[0], mask[1])
    assert not np.array_equal(mask, loss.keep_mask(2027, 330, both))
    assert (~mask[0].any(axis=1)).any() and (mask[0].sum(axis=1) == 3).any()


def test_interp_cache_and_summary_use_actual_inputs(monkeypatch):
    frames = []

    def score(artifact, data, frame, *args):
        frames.append(frame)
        return dict(detected=True, delay_min=0, MAE_restored=0, MAE_reported=1)

    monkeypatch.setattr(loss, "model", lambda path: None)
    monkeypatch.setattr(loss, "score", score)
    profiles = loss.cases("replay", ["env_only"], [0, 1], "interp", 1, (1, 12))
    rows = loss.replay_group((None, "offset", 2026, 1, profiles))
    assert len(frames) == 3
    assert rows[0]["env_missing_min"] == rows[2]["env_missing_min"] == 0
    assert not frames[0].equals(frames[1])
    assert frames[0][["W", "Ta"]].equals(frames[1][["W", "Ta"]])
    groups = list(loss.summarize(rows))
    assert len(groups) == 4
    assert {(g["loss_model"], g["burst_ticks"]) for g in groups} == {("iid", 1), ("burst", 12)}
    assert all(g["intra"] == "interp" and g["noise"] == 1 for g in groups)


def test_only_identical_warmup_is_reused(monkeypatch):
    starts = []

    class Detector:
        def __init__(self, artifact):
            self.count = 0

        def state_dict(self):
            return {"count": self.count}

        def load_state(self, state):
            self.count = state["count"]
            starts.append(self.count)

        def process(self, ts, t, p, w, ta):
            assert ts == self.count * loss.MINUTE
            self.count += 1
            return SimpleNamespace(T_rep=t, T_est=t, alarm=False, events=[])

    monkeypatch.setattr(loss, "StreamingDetector", Detector)
    data = loss.trajectory("offset", 2026)
    values, codes = loss.ideal_trace(data, 2026, "interp", 1)
    frame = loss.replay_input(values, codes == "ok")
    cache = {}
    loss.score(None, data, frame, 0, cache)
    frame.at[239, "T"] += .1
    expected = loss.score(None, data, frame, 0)
    assert loss.score(None, data, frame, 0, cache) == expected
    assert starts == [239]
    frame.at[238, "T"] += .1
    assert loss.score(None, data, frame, 0, cache) == loss.score(None, data, frame, 0)
    assert starts == [239]


@pytest.mark.parametrize("options", [
    ["--burst-ticks", "0"], ["--burst-ticks", "12", "12"], ["--burst-ticks", "1980"],
    ["--noise", "1"], ["--intra", "interp", "--noise", "-1"],
    ["--intra", "interp", "--noise", "nan"], ["--mode", "live", "--intra", "interp"],
    ["--mode", "edge", "--burst-ticks", "12"],
])
def test_replay_options_rejected_before_output(tmp_path, options):
    with pytest.raises(SystemExit) as error:
        main(["loss", "--output", str(tmp_path / "out"), *options])
    assert error.value.code == 2 and not (tmp_path / "out").exists()


def test_measured_freshness_and_stored_view():
    node = "lab01/fr01/env"
    key = secrets.token_bytes(32)

    def arrival(seq, ts, age):
        return ts + age, f"bft/v1/{node}/tele", seal(key, node, 1, seq, ts, {"T": seq + 1})

    # 첫 분의 마지막 표본은 ok이지만 15초 유예 시간을 넘겼다.
    messages = [arrival(0, 0, 30_000), arrival(1, 50_000, 26_000),
                arrival(2, 60_000, 30_001), arrival(3, 70_000, 3_600_000),
                arrival(4, 80_000, 3_600_001)]
    stats, views = live_loss.aggregate(0, 2, {node: key}, messages)
    assert stats["grace_drops"] == 1
    assert stats["msg_received_ratio"] == 4 / 24
    assert stats["late"] == 2 and stats["late_ratio"] == 2 / 5
    assert stats["stale_drops"] == 1 and stats["stale_ratio"] == 1 / 5
    assert [v["T"] for _, v in views["online"]] == [1, None]
    assert [v["T"] for _, v in views["stored"]] == [1.5, 3.5]


def test_b06_compares_two_views_of_one_capture(monkeypatch):
    case = loss.cases("edge", (), ())[-1]
    data = loss.trajectory("offset", 3).head(1)
    node = "lab01/fr01/pwr"
    key = secrets.token_bytes(32)
    msg = seal(key, node, 1, 0, 0, {"W": 42, "Ta": 25})
    calls = []

    def capture(*args):
        calls.append(args[0])
        return 0, {node: key}, [(45_000, f"bft/v1/{node}/tele", msg)]

    monkeypatch.setattr(live_loss, "transmit", capture)
    monkeypatch.setattr(live_loss, "trajectory", lambda *args: data)
    monkeypatch.setattr(live_loss, "model", lambda path: None)
    monkeypatch.setattr(live_loss, "score", lambda *args: {})
    rows, = live_loss.live_group((None, "offset", 3, 1, [case]))
    assert calls == [case]
    assert [(r["view"], r["pwr_missing_min"]) for r in rows] == [("online", 1), ("stored", 0)]
    assert all(r["env_missing_min"] == 1 and r["late_ratio"] == 1 for r in rows)


def test_summary_excludes_missed_delay_and_normal_controls():
    case = loss.cases("replay", ["env_only"], [5])[0]
    rows = [dict(**loss.label(case, kind, i, i), mode="replay", view="online",
                 msg_received_ratio=.9, late_ratio=0, stale_ratio=0,
                 detected=hit, delay_min=ttd, MAE_reported=None, MAE_restored=None)
            for i, (kind, hit, ttd) in enumerate([("none", None, None), ("offset", True, 0),
                                                 ("multi", True, 8), ("compoff_replay", False, None)])]
    result, = loss.summarize(rows)
    assert result["detection_rate"] == 2 / 3
    assert result["delay_min"] == 4 and result["delay_min_n"] == 2
    assert result["MAE_restored"] is None
    by_kind = {r["cps_attack"]: r for r in loss.summarize(rows, by_kind=True)}
    assert by_kind["none"]["detection_rate"] is None
    assert by_kind["compoff_replay"]["detection_rate"] == 0
    assert by_kind["offset"]["delay_min"] == 0


@pytest.mark.parametrize("mode", ["live", "edge"])
def test_live_requires_gate_before_training_or_output(tmp_path, monkeypatch, mode):
    monkeypatch.delenv("BFT_NETWORK_LIVE", raising=False)
    out = tmp_path / "out"
    with pytest.raises(SystemExit) as error:
        main(["loss", "--output", str(out), "--mode", mode])
    assert error.value.code == 2 and not out.exists()


@pytest.mark.parametrize("target", loss.TARGETS)
def test_live_link_selection_and_cleanup(monkeypatch, target):
    hosts, log = [], []

    @contextmanager
    def isolated(folder):
        yield

    @contextmanager
    def shaped(profile):
        log.append(profile.loss_pct)
        try:
            yield
        finally:
            log.append("closed")

    def connect(stack, host, arrivals=None):
        hosts.append(host)
        return SimpleNamespace(publish=lambda *a, **k: SimpleNamespace(rc=1))

    monkeypatch.setenv("BFT_NETWORK_LIVE", "1")
    monkeypatch.setattr(live_loss, "links", isolated)
    monkeypatch.setattr(live_loss, "client", connect)
    monkeypatch.setattr(live_loss, "impairment", shaped)
    monkeypatch.setattr(live_loss.time, "sleep", lambda _: None)
    case = loss.cases("live", [target], [5])[0]
    with pytest.raises(RuntimeError, match="QoS 1"):
        live_loss.transmit(case, loss.trajectory("offset", 1).head(1), 1)
    assert hosts == [live_loss.CONTROL, live_loss.TEST,
                     live_loss.TEST if target == "both" else live_loss.CONTROL]
    assert log == [5, "closed"]


@pytest.mark.skipif(os.getenv("BFT_NETWORK_LIVE") != "1", reason="로컬 Mosquitto 필요")
def test_qos1_client_on_loopback(tmp_path):
    async def check():
        binary = shutil.which(os.getenv("MOSQUITTO_BIN", "mosquitto"))
        arrivals = []
        async with asyncio.timeout(20), runtime.broker(binary, tmp_path) as port:
            with ExitStack() as stack:
                live_loss.client(stack, runtime.HOST, arrivals, port=int(port))
                sender = live_loss.client(stack, runtime.HOST, port=int(port))
                topic = "bft/v1/lab01/fr01/env/tele"
                info = sender.publish(topic, b"local", qos=1)
                info.wait_for_publish(timeout=5)
                assert info.is_published()
                while not arrivals:
                    await asyncio.sleep(.01)
                assert arrivals[0][1:] == (topic, b"local")

    asyncio.run(check())
