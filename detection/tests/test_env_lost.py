"""온도 채널 두절 경보 env_lost와 늦은 표본 기다리기 (규약 v1.5, #154). 벽시계 모드를 가짜 시계로 돌린다."""
import json

import pandas as pd
import pytest

from detection.engine import ENV_LOST_MIN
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


@pytest.fixture(scope="module")
def feed(tmp_path_factory):
    d = tmp_path_factory.mktemp("env")
    kf = d / "k.env"
    kf.write_text("\n".join(keygen_lines(IDS)), encoding="utf-8")
    ks = KeyStore(kf)
    pub = CollectPublisher()
    run([VirtualFridge("lab01", "fr01", build_scenario(70, seed=5), ks, BootCounter(d))], pub, T0, speed=0, log=None)
    return ks, [(m.topic, m.payload) for m in pub.messages if m.topic.endswith(("pwr/tele", "env/tele"))]


def _body(payload):
    return json.loads(json.loads(payload)["body"])


def _play(ks, art, tele, env_delay=lambda ts: 0, minutes=70, **kw):
    """10초 구간이 끝났을 때 발행하고 env에만 지연을 준다. 탐지기는 1초마다 tick한다.
    내보낸 메시지는 게이트웨이처럼 발행 순간에 검증하고, (발행 시각, 토픽 끝, ts, v) 목록으로 돌려준다."""
    arrivals = sorted((_body(p)["ts"] + 10_000 + (env_delay(_body(p)["ts"]) if "/env/" in t else 0), i, t, p)
                      for i, (t, p) in enumerate(tele))
    clock, out, last = {"now": T0}, [], {}

    def publish(t, p, r):
        code, body = verify(t, p, {IDS[3]: ks.get(IDS[3])}, last, now_ms=clock["now"], clock="wall")
        assert code == "ok", (code, clock["now"] - T0)
        last[body["id"]] = (body["boot"], body["seq"])
        out.append((clock["now"], t.rsplit("/", 1)[1], body["ts"], body["v"]))

    svc = DetectorService(art, "lab01", "fr01", {i: ks.get(i) for i in IDS[:2]}, Signer(IDS[3], ks.get(IDS[3]), 1),
                          publish=publish, clock="wall", log=None, now_ms=lambda: clock["now"], **kw)
    i = 0
    for now in range(T0, T0 + minutes * MIN + 100_000, 1_000):
        clock["now"] = now
        while i < len(arrivals) and arrivals[i][0] <= now:
            svc.on_message(*arrivals[i][2:])
            i += 1
        svc.tick()
    return svc, out


def _est(out):
    return {v["bin_ts"]: v for _, kind, _, v in out if kind == "est"}


def _lost(out, module="env_lost"):
    return [((now - T0) // 1000, v["event"], (v["onset_ts"] - T0) // MIN)
            for now, kind, _, v in out if kind == "alarm" and v["module"] == module]


def test_delayed_samples_are_used_and_not_stale(art, feed):
    """B-06의 가장 긴 조건(실제 지연 52초)에서도 지연이 없을 때와 추정값이 같고, 게이트웨이가 det/*를 받아 준다."""
    ks, tele = feed
    _, plain = _play(ks, art, tele)
    svc, slow = _play(ks, art, tele, lambda ts: 52_000 + (ts // 10_000 % 3) * 5_000)
    assert svc.verdicts["late"] > 300 and svc.binner.late == 0
    a, b = _est(plain), _est(slow)
    assert a == b and len(a) == 70
    assert not _lost(slow) and not _lost(slow, "power_lost")
    # 지연이 없으면 분이 끝난 직후에 구간 끝 시각으로, 있으면 발행 시각으로 서명한다
    assert all(now - T0 <= (v["bin_ts"] - T0) + MIN + 1_000 and ts == v["bin_ts"] + MIN
               for now, kind, ts, v in plain if kind == "est")
    assert all(ts == now for now, kind, ts, _ in slow if kind == "est")


def test_delay_beyond_wait_raises_env_lost(art, feed):
    """90초를 넘게 늦추면 표본을 쓰지 못한다. 그때는 env_lost로 알리고, 지연이 풀리면 끝난다."""
    ks, tele = feed
    delay = lambda ts: 200_000 if 30 * MIN <= ts - T0 < 40 * MIN else 0
    # 순서가 지켜지는 연결이라 뒤 표본도 앞 표본보다 먼저 오지 못한다
    fifo, prev = {}, 0
    for ts in sorted({_body(p)["ts"] for t, p in tele if "/env/" in t}):
        prev = max(prev, ts + 10_000 + delay(ts))
        fifo[ts] = prev - ts - 10_000
    svc, out = _play(ks, art, tele, fifo.get)
    start, end = _lost(out)
    assert start[1:] == ("start", 30) and end[1:] == ("end", 30)
    assert start[0] == (30 + ENV_LOST_MIN) * 60 + 90          # 5번째로 빠진 분이 끝나고 90초 뒤
    assert 0 <= end[0] - (41 + 25) * 60 <= 1                   # 30~40분이 빠졌다. 돌아온 지 25분째 분이 끝나면 풀린다 (v1.6)
    assert svc.binner.late > 0 and not _lost(out, "power_lost")


def test_env_never_arrives(art, feed):
    ks, tele = feed
    _, out = _play(ks, art, [m for m in tele if "/pwr/" in m[0]], minutes=10)
    assert [x[1:] for x in _lost(out)] == [("start", 0)]


def test_both_channels_lost_have_distinct_ts(art, feed):
    """저장소는 같은 시각의 경보를 덮어쓴다. 같은 분에 나가는 두 경보의 ts가 달라야 한다."""
    ks, tele = feed
    _, out = _play(ks, art, [m for m in tele if _body(m[1])["ts"] < T0 + 40 * MIN], minutes=50)
    ts = [t for _, kind, t, v in out if kind == "alarm" and v["event"] == "start" and v["module"].endswith("_lost")]
    assert len(ts) == 2 and ts[0] != ts[1]
    assert _lost(out)[0][0] == _lost(out, "power_lost")[0][0]


def test_env_lost_survives_restart(art, feed, tmp_path):
    """두절 상태를 저장했다가 이어 쓴다: 다시 켜도 start를 또 보내지 않는다. 이전 형식의 상태 파일도 읽는다."""
    ks, tele = feed
    p = tmp_path / "engine.json"
    svc, out = _play(ks, art, [m for m in tele if "/pwr/" in m[0] or _body(m[1])["ts"] < T0 + 40 * MIN],
                     minutes=50, engine_path=p)
    assert [x[1] for x in _lost(out)] == ["start"]
    svc.save_engine()

    def again():
        return DetectorService(art, "lab01", "fr01", {i: ks.get(i) for i in IDS[:2]}, Signer(IDS[3], ks.get(IDS[3]), 2),
                               publish=lambda t, p_, r: None, clock="wall", log=None, engine_path=p,
                               now_ms=lambda: svc.engine.last_bin_ts + 2 * MIN)
    assert again().resumed and again().env.active and not again().power.active
    st = json.loads(p.read_text(encoding="utf-8"))
    del st["env_watch"]
    p.write_text(json.dumps(st), encoding="utf-8")
    assert again().resumed and not again().env.active


def test_old_backlog_does_not_open_past_minutes(art, feed):
    """탐지기를 켜자마자 노드가 보관하던 옛 표본이 몰려와도 지난 구간을 발행하지 않는다."""
    ks, tele = feed
    msgs = [m for m in tele if "/env/" in m[0]]
    svc, out = _play(ks, art, msgs, lambda ts: max(0, T0 + 40 * MIN - ts - 10_000), minutes=45)
    assert svc.binner.late > 200 and svc.minutes == 0         # 전력이 없으니 엔진은 돌지 않는다
    assert min(v["onset_ts"] for _, k, _, v in out if k == "alarm") >= T0 + 38 * MIN


def test_evaluate_counts_env_lost_separately():
    n = 120
    gt = pd.DataFrame({"ts": [T0 + m * MIN for m in range(n)], "T_true": 4.0, "attack": None})
    est = pd.DataFrame({"bin_ts": gt["ts"], "T_rep": 4.0, "T_est": 4.0, "alarm": False})
    al = pd.DataFrame([{"ts": T0 + 50 * MIN, "event": "start", "module": m, "sensors": "?", "onset_ts": T0}
                       for m in ("env_lost", "power_lost", "level")])
    s = evaluate(gt, est, al)["summary"]
    assert (s["false_alarms"], s["power_lost_alarms"], s["env_lost_alarms"]) == (1, 1, 1)
