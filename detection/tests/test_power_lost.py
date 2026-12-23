"""전력 채널 두절 경보 power_lost (#82)."""
import json

import pandas as pd
import pytest

from detection.engine import POWER_LOST_MIN, PowerWatch
from detection.evaluate import evaluate
from detection.integrity import verify
from detection.service import DetectorService, Signer
from emulator.keys import KeyStore, keygen_lines
from emulator.publishers import CollectPublisher
from emulator.runner import VirtualFridge, run
from emulator.scenario import build_scenario
from emulator.state import BootCounter

T0 = 1_797_724_800_000
IDS = [f"lab01/fr01/{n}" for n in ("pwr", "env", "gt", "det")]
MIN = 60_000


def test_power_watch_sequence():
    w = PowerWatch(3)
    seq = [True, False, False, True, False, False, False, False, True, True]   # True = W 있음
    got = [w.step(i * MIN, x) for i, x in enumerate(seq)]
    assert got == [None, None, None, None, None, None, "start", None, None, None]   # 2분 끊김은 경보 없음
    later = [w.step(i * MIN, True) for i in range(10, 40)]
    assert later.index("end") + 10 == 31 and later.count("end") == 1   # 6번 빠졌으므로 첫 결측이 창에서 나간 분에 끝난다
    w = PowerWatch(3)
    for i in range(2):
        w.step(i * MIN, False)
    assert w.step(2 * MIN, False, outage=True) is None and w.run == 2   # 탐지기가 꺼져 있던 분은 세지 않는다
    assert w.step(3 * MIN, False) == "start" and w.onset_ts == 0
    with pytest.raises(ValueError):
        PowerWatch(0)


def _watch(has_w, w=None):
    w = w or PowerWatch()
    return [(i, ev, w.event(ev)["onset_ts"] // MIN) for i, x in enumerate(has_w) if (ev := w.step(i * MIN, x))]


def test_intermittent_blocking_is_reported():
    """4분 끊고 1분 통과시키기를 반복하면 연속 5분은 없지만 최근 30분의 절반이 넘게 빈다 (#136)."""
    has_w = [True] * 60 + [False, False, False, False, True] * 12 + [True] * 40
    got = _watch(has_w)
    assert [ev for _, ev, _ in got] == ["start", "end"]          # 방해가 이어지는 동안 껐다 켜지 않는다
    assert got[0][0] == 60 + 17 and got[0][2] == 60               # 15번째로 빠진 분에 울리고, 시작은 처음 빠진 분
    assert got[1][0] == 113 + 29                                  # 최근 30분에 빠진 분이 113, 115~118의 5분만 남은 분


def test_sparse_loss_is_not_reported():
    assert _watch([i % 10 >= 4 for i in range(300)]) == []        # 10분마다 4분(40%)은 기준 아래다
    assert _watch([i % 2 == 0 for i in range(300)])[0][:2] == (29, "start")   # 정확히 절반이면 울린다


def test_long_outage_ends_after_steady_recovery():
    got = _watch([True] * 40 + [False] * 60 + [True] * 26 + [False] + [True] * 40)
    assert [g[:2] for g in got] == [(44, "start"), (124, "end")]  # 회복 25분째에 끝나고, 한 분 빠져도 다시 울리지 않는다


@pytest.mark.parametrize("off,on,starts", [(4, 4, 1), (5, 5, 2), (5, 10, 2), (5, 15, 45), (5, 25, 30), (10, 10, 1),
                                           (4, 1, 1), (4, 6, 0)])
def test_repeated_blocking_does_not_flap(off, on, starts):
    """끊고 통과시키기를 900분 반복할 때 start 횟수 (규약 v1.6, #170). v1.5에서는 4분/4분이 110번, 5분/5분이 90번이었다."""
    got = _watch([i % (off + on) >= off for i in range(900)])
    assert sum(ev == "start" for _, ev, _ in got) == starts
    assert [ev for _, ev, _ in got] == (["start", "end"] * starts)[:len(got)]   # start와 end가 번갈아 나온다


@pytest.mark.parametrize("lost,recovery", [(5, 5), (6, 25), (10, 25), (15, 25), (30, 25), (120, 25)])
def test_end_comes_within_25_minutes_of_recovery(lost, recovery):
    got = _watch([True] * 40 + [False] * lost + [True] * 40)
    assert [ev for _, ev, _ in got] == ["start", "end"]
    assert got[1][0] - (40 + lost) + 1 == recovery


def test_end_needs_steady_values_even_if_few_are_missing():
    """빠진 분이 5분 이하여도 5분 연속 들어오기 전에는 끝나지 않는다."""
    got = _watch([True] * 40 + [False] * 5 + [True] * 4 + [False] + [True] * 40)
    assert [g[:2] for g in got][0] == (44, "start") and len(got) == 2
    assert got[1][0] == 41 + 29                                   # 6번 빠졌다. 41~44와 49의 5분만 남은 분


def test_watch_state_roundtrip_and_old_state():
    has_w = [True] * 5 + [False, False, False, False, True] * 8 + [True] * 40
    whole = _watch(has_w)
    assert [ev for _, ev, _ in whole] == ["start", "end"]
    for cut in range(len(has_w)):
        a, b = PowerWatch(), PowerWatch()
        first = _watch(has_w[:cut], a)
        b.load_state(json.loads(json.dumps(a.state_dict())))
        rest = [(i + cut, ev, b.event(ev)["onset_ts"] // MIN) for i, x in enumerate(has_w[cut:])
                if (ev := b.step((i + cut) * MIN, x))]
        assert first + rest == whole, cut
    old = PowerWatch()
    old.load_state({"limit": 5, "run": 7, "onset_ts": 0, "active": True})   # #136 이전에 저장한 상태
    assert [old.step(i * MIN, True) for i in range(7, 12)] == [None] * 4 + ["end"]
    v15 = PowerWatch()      # v1.5에서 저장: 0~9분이 빠지고 4분째 들어오는 중. v1.5라면 다음 분에 끝났다
    v15.load_state({"limit": 5, "run": 0, "onset_ts": 0, "active": True, "ok_run": 4,
                    "recent": [i * MIN for i in range(10)] + [None] * 4})
    assert [i for i in range(14, 60) if v15.step(i * MIN, True) == "end"] == [10 + 25 - 1]   # 돌아온 지 25분째


def test_longer_limit_is_not_overtaken_by_window_rule():
    assert _watch([True] * 5 + [False] * 25, PowerWatch(20)) == [(24, "start", 5)]


@pytest.fixture(scope="module")
def feed(tmp_path_factory):
    d = tmp_path_factory.mktemp("power")
    kf = d / "k.env"
    kf.write_text("\n".join(keygen_lines(IDS)), encoding="utf-8")
    ks = KeyStore(kf)
    pub = CollectPublisher()
    run([VirtualFridge("lab01", "fr01", build_scenario(160, seed=5), ks, BootCounter(d))], pub, T0, speed=0, log=None)
    return ks, [(m.topic, m.payload) for m in pub.messages if m.topic.endswith(("pwr/tele", "env/tele"))]


def _minute(payload):
    return (json.loads(json.loads(payload)["body"])["ts"] - T0) // MIN


def _service(ks, art, out, boot=1, **kw):
    keys = {i: ks.get(i) for i in IDS[:2]}
    return DetectorService(art, "lab01", "fr01", keys, Signer(IDS[3], ks.get(IDS[3]), boot),
                           publish=lambda t, p, r: out.append((t, p)), clock="message", log=None, **kw)


def _alarms(out):
    return [json.loads(json.loads(p)["body"])["v"] for t, p in out if t.endswith("/det/alarm")]


def _drop_pwr(tele, lo, hi):
    return [(t, p) for t, p in tele if not ("/pwr/" in t and lo <= _minute(p) < hi)]


def test_power_lost_start_and_end(art, feed):
    ks, tele = feed
    out = []
    svc = _service(ks, art, out)
    for t, p in _drop_pwr(tele, 100, 110):   # 전력 노드 10분 두절
        svc.on_message(t, p)
    svc.finish()
    ev = [a for a in _alarms(out) if a["module"] == "power_lost"]
    assert [a["event"] for a in ev] == ["start", "end"]
    assert ev[0]["onset_ts"] == ev[1]["onset_ts"] == T0 + 100 * MIN and ev[0]["sensors"] == "?"
    when = [json.loads(json.loads(p)["body"])["ts"] for t, p in out
            if t.endswith("/det/alarm") and json.loads(json.loads(p)["body"])["v"]["module"] == "power_lost"]
    assert when == [T0 + (100 + POWER_LOST_MIN) * MIN, T0 + 135 * MIN]   # 5번째 결측 분 끝, 돌아온 지 25분째 분 끝
    # 서명·순서가 규약대로다
    last = {}
    for t, p in out:
        code, body = verify(t, p, {IDS[3]: ks.get(IDS[3])}, last, clock="message")
        assert code == "ok"
        last[body["id"]] = (body["boot"], body["seq"])
    # det/est는 끊긴 동안에도 계속 나간다 (직전 전력값으로)
    est = [json.loads(json.loads(p)["body"])["v"]["bin_ts"] for t, p in out if t.endswith("/det/est")]
    assert all(T0 + m * MIN in est for m in range(100, 110))


def test_short_dropout_has_no_alarm(art, feed):
    ks, tele = feed
    out = []
    svc = _service(ks, art, out)
    for t, p in _drop_pwr(tele, 100, 100 + POWER_LOST_MIN - 1):
        svc.on_message(t, p)
    svc.finish()
    assert not [a for a in _alarms(out) if a["module"] == "power_lost"]


def test_power_never_arrives(art, feed):
    """탐지기를 켠 뒤 전력이 한 번도 안 오면 엔진은 돌지 않지만(det/est 없음) power_lost는 알린다."""
    ks, tele = feed
    out = []
    svc = _service(ks, art, out)
    for t, p in tele:
        if "/env/" in t and _minute(p) < 10:
            svc.on_message(t, p)
    svc.finish()
    assert not [t for t, _ in out if t.endswith("/det/est")]
    ev = _alarms(out)
    assert [(a["event"], a["module"], a["onset_ts"]) for a in ev] == [("start", "power_lost", T0)]


def _wall(ks, art, out, now, **kw):
    return DetectorService(art, "lab01", "fr01", {i: ks.get(i) for i in IDS[:2]}, Signer(IDS[3], ks.get(IDS[3]), 1),
                           publish=lambda t, p, r: out.append((t, p)), clock="wall", log=None,
                           now_ms=lambda: now["ms"], **kw)


def _tick(svc, now, seconds):
    for _ in range(seconds):
        now["ms"] += 1000
        svc.tick()


def test_both_channels_silent_from_the_start(art, feed):
    """켤 때부터 두 채널이 모두 끊겨 있어도 두절 경보가 한 번씩 울린다 (#207). 재접속으로 begin이 다시 불려도 같다."""
    ks, _ = feed
    out, now = [], {"ms": T0 + 20_000}
    svc = _wall(ks, art, out, now)
    svc.begin()
    _tick(svc, now, 200)
    svc.begin()
    _tick(svc, now, 700)
    assert sorted((a["event"], a["module"], a["onset_ts"]) for a in _alarms(out)) == [
        ("start", "env_lost", T0), ("start", "power_lost", T0)]
    last, first = {}, out[0]
    sent = json.loads(json.loads(first[1])["body"])["ts"]
    assert sent <= T0 + (POWER_LOST_MIN * 60 + 91) * 1000
    assert verify(*first, {IDS[3]: ks.get(IDS[3])}, last, now_ms=sent, clock="wall")[0] == "ok"
    assert not [t for t, _ in out if t.endswith("/det/est")]


def test_begin_does_not_change_a_normal_start(art, feed):
    """표본이 정상으로 오면 begin을 불러도 결과가 같다."""
    ks, tele = feed
    outs = []
    for begin in (False, True):
        out, now = [], {"ms": T0}
        svc = _wall(ks, art, out, now)
        if begin:
            svc.begin()
        for t, p in tele:
            ts = json.loads(json.loads(p)["body"])["ts"]
            if ts >= T0 + 40 * MIN:
                continue
            now["ms"] = max(now["ms"], ts + 500)
            svc.on_message(t, p)
            svc.tick()
        outs.append(out)
    assert len(outs[0]) >= 38 and outs[0] == outs[1]


@pytest.mark.parametrize("wrong", [0, T0 - 3 * 60 * MIN, T0 + 3 * 60 * MIN])
def test_clock_fixed_while_waiting(art, feed, wrong):
    """틀린 시계로 켠 뒤 시각이 맞춰져도 빈 구간을 끝없이 만들지 않고, 맞춘 시각부터 다시 세어 알린다 (#207)."""
    ks, _ = feed
    out, now = [], {"ms": wrong}
    svc = _wall(ks, art, out, now)
    svc.begin()
    _tick(svc, now, 600)
    assert len(out) == 2                       # 틀린 시각의 경보. 게이트웨이와 알림기는 거부한다
    now["ms"] = T0
    _tick(svc, now, 600)
    assert sorted((a["event"], a["module"], a["onset_ts"]) for a in _alarms(out[2:])) == [
        ("start", "env_lost", T0), ("start", "power_lost", T0)]
    last, sent = {}, T0 + (POWER_LOST_MIN * 60 + 91) * 1000
    for t, p in out[2:]:                       # 앞선 시계로 낸 ts를 이어 써서 future가 되지 않는다
        code, body = verify(t, p, {IDS[3]: ks.get(IDS[3])}, last, now_ms=sent, clock="wall")
        assert code == "ok"
        last[body["id"]] = (body["boot"], body["seq"])


def test_dropped_late_sample_is_not_the_first_sample(art, feed):
    """켜기 전 시각의 늦은 표본은 버린다. 그 뒤 시계가 바뀌어도 빈 구간으로 메우지 않는다 (#211 리뷰)."""
    ks, tele = feed
    out, now = [], {"ms": T0 + 10 * MIN}
    svc = _wall(ks, art, out, now)
    svc.begin()
    svc.on_message(*tele[0])
    assert svc.verdicts == {"late": 1} and svc.binner.late == 1
    now["ms"] += 600 * MIN
    svc.tick()
    assert out == [] and svc.binner.next_min == now["ms"] // MIN


def test_power_lost_survives_restart(art, feed, tmp_path):
    ks, tele = feed
    paths = dict(last_path=tmp_path / "last.json", engine_path=tmp_path / "engine.json")
    msgs = _drop_pwr(tele, 100, 112)
    out1, out2 = [], []
    first = _service(ks, art, out1, **paths)
    for t, p in msgs:
        if _minute(p) >= 108:
            break
        first.on_message(t, p)
    first.finish()
    first._save_last()
    first.save_engine()
    assert [a["event"] for a in _alarms(out1) if a["module"] == "power_lost"] == ["start"]
    second = _service(ks, art, out2, boot=2, **paths)
    for t, p in msgs:
        if _minute(p) >= 108:
            second.on_message(t, p)
    second.finish()
    assert second.resumed and second.power.active is False
    assert [a["event"] for a in _alarms(out2) if a["module"] == "power_lost"] == ["end"]   # 시작을 다시 보내지 않는다


def test_restart_gap_is_not_power_loss(art, feed, tmp_path):
    """탐지기가 꺼져 있던 공백(빈 구간으로 메움)은 전력 두절이 아니다."""
    ks, tele = feed
    paths = dict(last_path=tmp_path / "last.json", engine_path=tmp_path / "engine.json")
    first = _service(ks, art, [], **paths)
    for t, p in tele:
        if _minute(p) >= 60:
            break
        first.on_message(t, p)
    first.finish()
    first._save_last()
    first.save_engine()
    out = []
    second = _service(ks, art, out, boot=2, **paths)
    for t, p in tele:
        if _minute(p) >= 60 + POWER_LOST_MIN + 3:
            second.on_message(t, p)
    second.finish()
    assert second.resumed and second.filler == POWER_LOST_MIN + 3
    assert not [a for a in _alarms(out) if a["module"] == "power_lost"]


def test_evaluate_counts_power_lost_separately():
    n = 120
    gt = pd.DataFrame({"ts": [T0 + m * MIN for m in range(n)], "T_true": 4.0, "attack": None})
    est = pd.DataFrame({"bin_ts": gt["ts"], "T_rep": 4.0, "T_est": 4.0, "alarm": False})
    al = pd.DataFrame([{"ts": T0 + 50 * MIN, "event": "start", "module": "power_lost", "sensors": "?", "onset_ts": T0},
                       {"ts": T0 + 60 * MIN, "event": "end", "module": "power_lost", "sensors": "?", "onset_ts": T0}])
    s = evaluate(gt, est, al)["summary"]
    assert s["false_alarms"] == 0 and s["power_lost_alarms"] == 1
