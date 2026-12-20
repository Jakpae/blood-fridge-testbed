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
    means = loss.replay_input(values, np.array([[6, 0, 1], [6, 2, 0]]))
    assert means.iloc[0].equals(values.iloc[0])
    assert means.iloc[1].isna().tolist() == [True, True, False, False]
    assert means.iloc[2].isna().tolist() == [False, False, True, True]
    assert means.at[2, "T"] == values.at[2, "T"]
    assert not values.isna().any().any()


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
