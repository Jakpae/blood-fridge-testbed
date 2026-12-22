"""EXP-B의 대응 표본, 집계 분모, 신선도와 실시간 실행 경계를 검사한다."""
import asyncio
import csv
import hashlib
import os
import secrets
import shutil
from contextlib import ExitStack, contextmanager
from pathlib import Path
from types import SimpleNamespace

import joblib
import numpy as np
import pandas as pd
import pytest

from emulator.envelope import seal
from network.experiments import live_loss, loss, runtime
from network.experiments.__main__ import main


def fake_model(path, /, **meta):
    art = dict.fromkeys(("power", "thermal", "virtual", "scale", "thr"))
    joblib.dump(dict(art, _meta=meta), path)
    return path


@pytest.mark.parametrize("meta,kind", [({}, "unknown"), ({"source": "sim"}, "unknown"),
                                         ({"source": "csv", "path": "private"}, "csv")])
def test_model_kind_without_quick_flag(tmp_path, meta, kind):
    record = loss.model_record("fr01", fake_model(tmp_path / "model.joblib", **meta), False)
    assert record["model_kind"] == kind
    assert "private" not in str(record)


def test_default_control_and_generated_model(tmp_path, monkeypatch):
    from detection import __main__ as detection

    def calibrate(args):
        assert "--quick" in args
        fake_model(Path(args[-1]), source="sim", quick=True)

    kinds = []
    monkeypatch.setattr(detection, "main", calibrate)
    monkeypatch.setattr(loss, "replay_trial", lambda tasks: kinds.extend(t[1] for t in tasks) or [])
    out = tmp_path / "default"
    main(["loss", "--trials", "1", "--output", str(out)])
    assert kinds == [*loss.CORE, "none"]
    with (out / "models.csv").open(encoding="utf8") as stream:
        record, = csv.DictReader(stream)
    assert record["model_kind"] == "quick" and record["generated"] == "True"
    assert len(record["sha256"]) == 64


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


@pytest.mark.parametrize("delay,jitter", [(5000, 1000), (20000, 5000), (35000, 2000)])
def test_single_edge_profile(tmp_path, monkeypatch, delay, jitter):
    seen = []
    monkeypatch.setattr(live_loss, "preflight", lambda args: None)

    def capture(task):
        seen.extend(task[-1])
        return []

    monkeypatch.setattr(live_loss, "live_group", capture)
    assert main(["loss", "--mode", "edge", "--edge-delay-ms", str(delay), "--trials", "1",
                 "--artifact", str(fake_model(tmp_path / "unused.joblib")), "--kinds", "offset", "--output", str(tmp_path / "edge")]) == 0
    case, = seen
    assert (case.profile.delay_ms, case.profile.jitter_ms) == (delay, jitter)


def test_namespace_loopbacks_and_permanent_neighbors(tmp_path, monkeypatch):
    from contextlib import nullcontext
    current = 0
    commands = []

    def unshare(flag):
        nonlocal current
        current += 1

    def setns(fd, flag):
        nonlocal current
        current = fd

    def namespace(path):
        fd = current
        return nullcontext(SimpleNamespace(fileno=lambda: fd))

    monkeypatch.setattr(live_loss, "open", namespace, raising=False)
    monkeypatch.setattr(os, "CLONE_NEWNET", 1, raising=False)
    monkeypatch.setattr(os, "unshare", unshare, raising=False)
    monkeypatch.setattr(os, "setns", setns, raising=False)
    broker = SimpleNamespace(pid=42, terminate=lambda: None, poll=lambda: None)
    monkeypatch.setattr(live_loss.subprocess, "Popen", lambda cmd: nullcontext(broker))
    monkeypatch.setattr(live_loss, "ip", lambda *args: commands.append((current, args)))
    with live_loss.links(tmp_path):
        assert current == 2
    assert current == 0
    for ns in (1, 2):
        assert next(args for n, args in commands if n == ns) == ("link", "set", "lo", "up")
    macs = {args[2]: args[4] for _, args in commands if args[:2] == ("link", "set") and args[3] == "address"}
    assert len(set(macs.values())) == 4
    for i in range(2):
        tx, rx = f"bft{i}", f"rx{i}"
        for ns, dev, other, peer in [(1, rx, tx, 2 + 4*i), (2, tx, rx, 1 + 4*i)]:
            assert (ns, ("neigh", "replace", f"10.42.0.{peer}", "lladdr", macs[other],
                         "dev", dev, "nud", "permanent")) in commands


@pytest.mark.parametrize("kind", (*loss.CORE, "spike", "drift", "defrost_freeze"))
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


@pytest.mark.parametrize("ticks", [12, 30, 90, 180])
def test_burst_length_pairing_and_rate(ticks):
    profiles = loss.cases("replay", loss.TARGETS, loss.RATES, "interp", 1, (ticks,))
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
            assert np.all(edges[1::2] - edges[::2] == ticks)
            assert abs((~channel).mean() - both.profile.loss_pct / 100) < ticks / len(channel)
        previous = mask
    assert not np.array_equal(mask[0], mask[1])
    assert not np.array_equal(mask, loss.keep_mask(2027, 330, both))
    assert (~mask[0].any(axis=1)).any()
    if ticks == 12:
        assert (mask[0].sum(axis=1) == 3).any()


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
    ["--edge-delay-ms", "5000"], ["--mode", "live", "--edge-delay-ms", "20000"],
    ["--mode", "edge", "--edge-delay-ms", "10000"],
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

    # 둘째 분의 첫 late는 마감 전에, 다음 late는 마감 뒤에 도착한다.
    messages = [arrival(0, 0, 30_000), arrival(1, 50_000, 26_000),
                arrival(2, 60_000, 30_001), arrival(3, 70_000, 3_600_000),
                arrival(4, 80_000, 3_600_001)]
    stats, views = live_loss.aggregate(0, 2, {node: key}, messages)
    assert stats["age_samples"] == stats["env_age_samples"] == 5
    assert stats["age_median_ms"] == 30_001
    assert stats["age_p95_ms"] == stats["age_max_ms"] == 3_600_001
    assert stats["pwr_age_median_ms"] is None
    assert stats["grace_drops"] == 1
    assert stats["msg_received_ratio"] == 4 / 24
    assert stats["late"] == 2 and stats["late_ratio"] == 2 / 5
    assert stats["stale_drops"] == 1 and stats["stale_ratio"] == 1 / 5
    assert [v["T"] for _, v in views["online"]] == [1.5, 3]
    assert [v["T"] for _, v in views["stored"]] == [1.5, 3.5]


@pytest.mark.parametrize("now, accepted", [(60_000, True), (149_999, True), (150_000, False), (150_001, False)])
def test_online_deadline_and_idle_timer(now, accepted):
    keys = {f"lab01/fr01/{role}": secrets.token_bytes(32) for role in ("env", "pwr")}

    def last(role, received):
        node = f"lab01/fr01/{role}"
        payload = seal(keys[node], node, 1, 0, 50_000, {"T": 4} if role == "env" else {"W": 42})
        return received, f"bft/v1/{node}/tele", payload

    closed = []
    stats, views = live_loss.aggregate(0, 3, keys, [last("pwr", 60_000), last("env", now)],
                                       closed_at=closed)
    assert closed == [min(now, 150_000), 210_000, 270_000]
    assert stats["grace_drops"] == int(not accepted)
    assert views["online"][0][1]["T"] == (4 if accepted else None)
    assert views["stored"][0][1]["T"] == 4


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
    times = []
    monkeypatch.setattr(live_loss, "score", lambda *args, closed_at: times.append(closed_at) or {})
    rows, = live_loss.live_group((None, "offset", 3, 1, [case]))
    assert calls == [case]
    assert times == [[150_000], None]
    assert [(r["view"], r["pwr_missing_min"]) for r in rows] == [("online", 0), ("stored", 0)]
    assert all(r["env_missing_min"] == 1 and r["late_ratio"] == 1 for r in rows)


def test_summary_excludes_missed_delay_and_normal_controls():
    case = loss.cases("replay", ["env_only"], [5])[0]
    rows = [dict(**loss.label(case, kind, i, i), mode="replay", view="online",
                 msg_received_ratio=.9, late_ratio=0, stale_ratio=0,
                 detected=hit, delay_min=ttd, MAE_reported=None, MAE_restored=None)
            for i, (kind, hit, ttd) in enumerate([("none", None, None), ("offset", True, 0),
                                                 ("multi", True, 8), ("compoff_replay", False, None)])]
    rows[1]["alert_delay_min"] = 1.25
    rows[2]["alert_delay_min"] = 8.5
    result, = loss.summarize(rows)
    assert result["alert_delay_min"] == 4.875 and result["alert_delay_min_n"] == 2
    assert result["detection_rate"] == 2 / 3
    assert result["delay_min"] == 4 and result["delay_min_n"] == 2
    assert result["MAE_restored"] is None
    by_kind = {r["cps_attack"]: r for r in loss.summarize(rows, by_kind=True)}
    assert by_kind["none"]["detection_rate"] is None
    assert by_kind["compoff_replay"]["detection_rate"] == 0
    assert by_kind["offset"]["alert_delay_min"] == 1.25
    assert by_kind["none"]["alert_delay_min"] is None
    assert by_kind["offset"]["delay_min"] == 0
    assert by_kind["offset"]["delta_delay_min_n"] == 0
    assert by_kind["offset"]["delta_delay_min_mean"] is None
    assert by_kind["offset"]["delta_MAE_restored_median"] is None


@pytest.mark.parametrize("mode,target", [("replay", "both"), ("live", "env_only"), ("live", "both")])
def test_kind_deltas_match_seed_before_aggregation(mode, target):
    zero, high = loss.cases(mode, [target], [0, 20])

    def row(case, seed, mae, delay, kind="drift"):
        return dict(**loss.label(case, kind, seed, 1), mode=mode, view="online",
                    msg_received_ratio=.9, late_ratio=0, stale_ratio=0, detected=delay is not None,
                    delay_min=delay, MAE_reported=None, MAE_restored=mae)

    # 0%가 뒤에 오고 시드 순서가 달라도 같은 시드끼리만 뺀다.
    rows = [row(high, 3, 4, 8), row(high, 1, 9, 9), row(high, 2, 2, 0),
            row(zero, 1, 1, 0), row(zero, 2, 5, 5), row(zero, 3, 6, 7),
            row(high, 4, np.nan, 2), row(zero, 4, 1, 1),
            row(high, 5, None, None), row(zero, 5, 2, 2),
            row(high, 6, 3, 1), row(zero, 6, None, None),
            row(high, 7, 4, 4), row(zero, 7, 1, 1, "offset")]
    result, base, _ = loss.summarize(rows, by_kind=True)
    assert result["delta_MAE_restored_n"] == 3
    assert result["delta_MAE_restored_median"] == -2
    assert result["delta_MAE_restored_mean"] == 1
    assert result["delta_delay_min_n"] == 4
    assert result["delta_delay_min_median"] == 1
    assert result["delta_delay_min_mean"] == 1.5
    assert base["delta_delay_min_median"] == base["delta_MAE_restored_mean"] == 0
    assert "delta_delay_min_mean" not in next(loss.summarize(rows))


def test_kind_deltas_do_not_borrow_a_different_control():
    case = loss.cases("replay", ["both"], [0], "interp", 1, (30,))[0]
    base = dict(**loss.label(case, "spike", 2026, 1), mode="replay", view="online",
                msg_received_ratio=1, late_ratio=0, stale_ratio=0, detected=True,
                delay_min=0, MAE_reported=None, MAE_restored=0)
    high = dict(base, loss_pct=10, delay_min=1, MAE_restored=1)
    for other in [dict(base, burst_ticks=90), dict(base, impair_target="env_only"),
                  dict(base, noise=0), dict(base, seed=2027), dict(base, view="stored"),
                  dict(base, fridge_id="fr02")]:
        result = next(loss.summarize([high, other], by_kind=True))
        assert result["delta_MAE_restored_n"] == result["delta_delay_min_n"] == 0
    edge = dict(base, scenario_id="B-06", delay_ms=5000, mode="qos1")
    assert next(loss.summarize([edge], by_kind=True))["delta_delay_min_n"] == 0


def test_alarm_already_active_can_have_mae_without_a_new_detection():
    # 공격 전 오경보가 이어지면 지연은 결측이어도 경보 활성 구간의 MAE는 남는다.
    base = dict(fridge_id="fr01", seed=2026, MAE_restored=.125, delay_min=0, detected=True)
    missed = dict(base, MAE_restored=.25, delay_min=None, detected=False)
    result = loss.paired_deltas([missed], [base])
    assert result["delta_delay_min_n"] == 0
    assert result["delta_delay_min_median"] is None
    assert result["delta_MAE_restored_n"] == 1
    assert result["delta_MAE_restored_median"] == .125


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

    def connect(stack, host, arrivals=None, *, fridge_id="fr01"):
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


def test_score_miss_power_outage_and_matched_control(monkeypatch):
    start = 73 * loss.MINUTE
    n = loss.WARMUP + loss.DURATION

    class Detector:
        def __init__(self, events):
            self.events = events

        def process(self, ts, *args):
            i = (ts - start) // loss.MINUTE
            events = [{"event": "start", "module": "test", "onset_ts": ts}] if i in self.events else []
            # 실제 엔진처럼 start 이벤트가 난 분에 alarm이 켜진다. 이벤트가 없으면 공격 전부터 켜진 경보를 흉내 낸다.
            alarm = i in self.events if self.events else i == loss.WARMUP - 1
            return SimpleNamespace(T_rep=None if i == loss.WARMUP else 6., T_est=5., alarm=alarm, events=events)

    monkeypatch.setattr(loss, "StreamingDetector", Detector)
    data = pd.DataFrame({"T_true": 4., "attack": [None] * loss.WARMUP + ["offset"] * loss.DURATION})
    frame = pd.DataFrame(1., columns=["T", "P", "W", "Ta"], index=range(n))
    frame.loc[loss.WARMUP:loss.WARMUP + 6, ["W", "T"]] = np.nan
    missed = loss.score([], data, frame, start)
    assert missed["env_lost_alarms"] == 1
    assert missed["power_lost_alarms"] == 1 and missed["alarm_before"]
    assert not missed["detected"] and missed["delay_min"] is None
    assert missed["delay_obs_min"] == loss.DURATION and missed["control_alarms"] is None
    assert missed["MAE_reported_all"] == 2 and missed["reported_min"] == loss.DURATION - 1
    assert missed["MAE_restored_all"] == 1 and missed["restored_min"] == loss.DURATION
    closes = [start + (i + 1) * loss.MINUTE + 90_000 for i in range(n)]
    assert loss.score([loss.WARMUP], data, frame, start)["delay_min"] == 0
    # 90초를 기다린 경보도 원인이 된 분으로 센다. 공격 직전 분의 오경보는 탐지가 되지 않는다 (#170).
    assert loss.score([loss.WARMUP], data, frame, start, closed_at=closes)["delay_min"] == 0
    before = loss.score([loss.WARMUP - 1], data, frame, start, closed_at=closes)
    assert not before["detected"] and before["false_alarms"] == 1
    data["attack"] = None
    control = loss.score([loss.WARMUP - 1, loss.WARMUP, n - 1], data, frame, start)
    assert control["control_alarms"] == 2 and control["control_detected"]
    assert control["detected"] is None and control["power_lost_alarms"] == 1


def test_random_start_matches_control_history():
    case = loss.Case("B-06", "env_only", loss.cases("edge", (), ())[0].profile,
                     fridge_index=1, random_start=True)
    start = case.window_start(2026)
    assert loss.DAY < start < 2 * loss.DAY
    attack = loss.trajectory("offset", 2026, start, case.fridge_index)
    control = loss.trajectory("none", 2026, start, case.fridge_index)
    assert control.attack.isna().all() and attack.attack.notna().sum() == loss.DURATION
    assert attack.attack.first_valid_index() == loss.WARMUP
    pd.testing.assert_frame_equal(attack.head(loss.WARMUP), control.head(loss.WARMUP))


def test_seeded_start_and_per_fridge_csv(tmp_path, monkeypatch):
    for number in (1, 2):
        fake_model(tmp_path / f"fr{number:02}.joblib", source="sim", quick=number == 2)
    out = tmp_path / "out"
    monkeypatch.setattr(live_loss, "preflight", lambda args: None)

    def fake_group(task):
        path, kind, seed, trial, (case,) = task
        assert path.stem == case.fridge_id
        samples = {"env": [10000] if trial == 1 else [30000, 40000, 50000]}
        control = kind == "none"
        yield [dict(**loss.label(case, kind, seed, trial), mode="qos1", view="online",
                    detected=None if control else False, delay_obs_min=None if control else 90,
                    MAE_restored_all=None if control else 1, alarm_before=None if control else True,
                    power_lost_alarms=1, env_lost_alarms=2, control_detected=True if control else None,
                    control_alarms=2 if control else None, _ages=samples, **loss.sample_ages([samples]))]

    monkeypatch.setattr(live_loss, "live_group", fake_group)
    main(["loss", "--mode", "edge", "--edge-delay-ms", "20000", "--trials", "2",
          "--fridges", "2", "--models", str(tmp_path), "--random-start", "--kinds", "offset", "none",
          "--output", str(out)])

    def read(name):
        with (out / name).open(encoding="utf8") as file:
            return list(csv.DictReader(file))

    records = read("models.csv")
    assert [r["model_kind"] for r in records] == ["full", "quick"]
    for r in records:
        assert r["generated"] == "False"
        assert r["sha256"] == hashlib.sha256((tmp_path / (r["fridge_id"] + ".joblib")).read_bytes()).hexdigest()
    rows = read("impairment_episodes.csv")
    assert len(rows) == 8 and "_ages" not in rows[0]
    starts = {r["seed"]: r["window_start_sim_min"] for r in rows}
    assert len(set(starts.values())) == 2
    assert all(starts[r["seed"]] == r["window_start_sim_min"] for r in rows)
    assert loss.cases("edge", (), ())[0].window_start(42) == loss.DAY
    assert all(r["env_lost_alarms"] == "2" for r in rows)
    summary = read("summary.csv")
    assert all(r["env_lost_alarms"] == "8" for r in summary)
    assert len(summary) == 2 and {r["fridge_id"] for r in summary} == {"fr01", "fr02"}
    assert all(r["age_median_ms"] == "35000.0" and r["power_lost_alarms"] == "4" for r in summary)
    for row in read("summary_by_kind.csv"):
        assert row["env_lost_alarms"] == "4"
        assert float(row["delay_ms"]) == 20000 and row["age_p95_ms"] == "50000"
        if row["cps_attack"] == "none":
            assert row["control_alarms"] == "4" and row["control_detected"] == "2"
            assert row["episodes"] == "0"
        else:
            assert row["alarm_before"] == "2" and row["delay_obs_min"] == "90.0"
            assert row["MAE_restored_all_n"] == "2" and not row["control_detected"]


def test_yaml_control_window_and_episode_fields(monkeypatch):
    from detection import evaluate
    from network.experiments.reports import episode_rows

    config = SimpleNamespace(minutes=3, options=("--at", "1", "--attack-len", "1"))
    gt = pd.DataFrame({"ts": np.arange(18) * 10000, "T_true": 4., "attack": None})
    est = pd.DataFrame({"bin_ts": np.arange(3) * loss.MINUTE, "T_rep": 6., "T_est": 5., "alarm": False})
    alarms = pd.DataFrame({"ts": np.arange(1, 4) * loss.MINUTE, "event": "start"})
    monkeypatch.setattr(evaluate, "from_messages", lambda messages: (gt, est, alarms))
    control, = episode_rows({}, config, [], [])
    assert control["alert_delay_min"] is None
    assert control["control_alarms"] == 1 and control["control_detected"]
    gt.loc[6:11, "attack"] = "offset"
    row, = episode_rows({}, config, [], [])
    assert row["control_alarms"] is None and row["delay_obs_min"] == 0
    assert row["MAE_reported_all"] == 2 and row["MAE_restored_all"] == 1
    assert row["reported_min"] == row["restored_min"] == 1

    # #172 평가기의 소수 분 값이 회차 CSV까지 그대로 전달되는지 확인한다.
    original = evaluate.evaluate

    def with_alert(*args, **kwargs):
        result = original(*args, **kwargs)
        result["episodes"][0]["alert_delay_min"] = 1.25
        return result

    monkeypatch.setattr(evaluate, "evaluate", with_alert)
    row, = episode_rows({}, config, [], [])
    assert row["alert_delay_min"] == 1.25


def test_finished_network_thread_does_not_lose_the_run():
    """연결을 닫는 사이 paho 스레드가 먼저 끝나도 기록을 잃지 않는다. 다른 오류는 숨기지 않는다."""
    class Finished:
        _thread = None

        def loop_stop(self):
            raise AttributeError("'NoneType' object has no attribute 'join'")

    live_loss.stop_loop(Finished())
    running = Finished()
    running._thread = object()
    with pytest.raises(AttributeError):
        live_loss.stop_loop(running)
