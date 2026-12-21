"""탐지기 재시작: 저장한 엔진 상태를 이어 써서 예열 30분 동안 경보가 꺼지지 않는다.

에뮬레이터 메시지를 분 경계에서 둘로 나눠, 앞부분을 처리한 서비스를 종료(finish, 상태 저장)하고
새 서비스로 뒷부분을 처리한다. 끊김 없이 한 번에 처리한 결과와 같아야 한다.
"""
import json

import pytest

from detection.engine import H, StreamingDetector
from detection.service import DetectorService, Signer
from emulator.keys import KeyStore, keygen_lines
from emulator.publishers import CollectPublisher
from emulator.runner import VirtualFridge, run
from emulator.scenario import AttackSpec, build_scenario
from emulator.state import BootCounter

T0 = 1_797_724_800_000
IDS = [f"lab01/fr01/{n}" for n in ("pwr", "env", "gt", "det")]
N_MIN = 300
ATTACK_AT = 250


@pytest.fixture(scope="module")
def feed(tmp_path_factory):
    d = tmp_path_factory.mktemp("resume")
    kf = d / "k.env"
    kf.write_text("\n".join(keygen_lines(IDS)), encoding="utf-8")
    ks = KeyStore(kf)
    df = build_scenario(N_MIN, seed=2026, attack=AttackSpec("offset", ATTACK_AT))
    pub = CollectPublisher()
    run([VirtualFridge("lab01", "fr01", df, ks, BootCounter(d))], pub, T0, speed=0, log=None)
    tele = [(m.topic, m.payload) for m in pub.messages if m.topic.endswith(("pwr/tele", "env/tele"))]
    return ks, tele


def _minute(payload) -> int:
    return (json.loads(json.loads(payload)["body"])["ts"] - T0) // 60_000


def _service(art, ks, out, boot=1, **kw):
    keys = {i: ks.get(i) for i in IDS[:2]}
    kw.setdefault("log", None)
    return DetectorService(art, "lab01", "fr01", keys, Signer(IDS[3], ks.get(IDS[3]), boot),
                           publish=lambda t, p, r: out.append((t, p)), clock="message", **kw)


def _values(out, kind):
    return [json.loads(json.loads(p)["body"])["v"] for t, p in out if t.endswith(f"/det/{kind}")]


def _play(svc, msgs):
    for t, p in msgs:
        svc.on_message(t, p)
    svc.finish()


def _stop(svc):
    """run_mqtt의 종료 처리와 같다: 남은 구간을 닫고 카운터와 엔진 상태를 저장한다."""
    svc.finish()
    svc._save_last()
    svc.save_engine()


@pytest.fixture(scope="module")
def reference(art, feed):
    ks, tele = feed
    out = []
    _play(_service(art, ks, out), tele)
    return _values(out, "est"), _values(out, "alarm")


def _restart(art, feed, tmp_path, split, skip=0, **kw):
    """split분까지 처리하고 종료한 뒤, split+skip분부터 새 서비스로 처리한다 (skip: 꺼져 있던 분)."""
    ks, tele = feed
    paths = dict(last_path=tmp_path / "last.json", engine_path=tmp_path / "engine.json")
    out1, out2 = [], []
    first = _service(art, ks, out1, **paths)
    for t, p in tele:
        if _minute(p) >= split:
            break
        first.on_message(t, p)
    _stop(first)
    second = _service(art, ks, out2, boot=2, **paths, **kw)
    _play(second, [(t, p) for t, p in tele if _minute(p) >= split + skip])
    return first, second, out1, out2


def _first_start(alarms):
    return next(a for a in alarms if a["event"] == "start")


@pytest.mark.parametrize("split", [ATTACK_AT - 5, ATTACK_AT + 40])   # 공격 직전, 경보가 켜진 동안
def test_resume_matches_uninterrupted(art, feed, tmp_path, reference, split):
    ref_est, ref_alarm = reference
    assert any(e["alarm"] for e in ref_est if e["bin_ts"] < T0 + (split + 1) * 60_000) == (split > ATTACK_AT)
    first, second, out1, out2 = _restart(art, feed, tmp_path, split)
    assert second.resumed and second.engine.count == len(ref_est)
    est = _values(out1, "est") + _values(out2, "est")
    assert est == ref_est                                    # 점수, 경보, 복원 온도까지 모두 같다
    assert _values(out1, "alarm") + _values(out2, "alarm") == ref_alarm   # 경보 시작이 두 번 나가지 않는다


def test_without_resume_alarm_is_blind_for_warmup(art, feed, tmp_path, reference):
    """고치기 전 동작: 상태를 버리면 재시작 뒤 30분 동안 경보가 없다 (공격이 진행 중이어도)."""
    ref_est, _ = reference
    split = ATTACK_AT - 5
    ref_start = _first_start(reference[1])
    assert ref_start and min(e["bin_ts"] for e in ref_est if e["alarm"]) < T0 + (split + H) * 60_000
    _, second, _, out2 = _restart(art, feed, tmp_path, split, resume=False)
    assert not second.resumed
    est = _values(out2, "est")
    assert not any(e["alarm"] for e in est if e["bin_ts"] < T0 + (split + H) * 60_000)


def test_gap_is_filled_and_not_published(art, feed, tmp_path, reference):
    ref_est, _ = reference
    split, skip = 200, 5
    _, second, _, out2 = _restart(art, feed, tmp_path, split, skip=skip)
    assert second.resumed and second.filler == skip
    est = _values(out2, "est")
    assert est[0]["bin_ts"] == T0 + (split + skip) * 60_000   # 꺼져 있던 분은 발행하지 않는다
    assert second.engine.count == len(ref_est)               # 엔진에는 빈 구간으로 넣어 분 번호가 이어진다
    assert _first_start(_values(out2, "alarm"))               # 공격은 여전히 잡는다


def test_long_gap_starts_fresh(art, feed, tmp_path):
    split = 100
    _, second, _, out2 = _restart(art, feed, tmp_path, split, skip=H + 1)
    assert not second.resumed and second.filler == 0
    assert second.engine.count == second.minutes             # 새 엔진


def test_clock_going_backwards_starts_fresh(art, feed, tmp_path):
    """재생을 처음부터 다시 돌리면 (메시지 시각이 저장한 상태보다 앞) 새로 시작한다."""
    ks, tele = feed
    paths = dict(last_path=None, engine_path=tmp_path / "engine.json")
    first = _service(art, ks, [], **paths)
    _play(first, [(t, p) for t, p in tele if _minute(p) < 60])
    first.save_engine()
    out = []
    second = _service(art, ks, out, boot=2, **paths)
    _play(second, [(t, p) for t, p in tele if _minute(p) < 40])
    assert not second.resumed and second.engine.count == second.minutes
    assert _values(out, "est")[0]["bin_ts"] == T0


@pytest.mark.parametrize("damage", ["garbage", "artifact", "length"])
def test_bad_state_file_starts_fresh(art, feed, tmp_path, damage, capsys):
    import io
    ks, tele = feed
    p = tmp_path / "engine.json"
    first = _service(art, ks, [], engine_path=p)
    _play(first, [(t, p_) for t, p_ in tele if _minute(p_) < 40])
    first.save_engine()
    if damage == "garbage":
        p.write_text("{not json", encoding="utf-8")
    else:
        st = json.loads(p.read_text(encoding="utf-8"))
        if damage == "artifact":
            st["artifact"] = "0" * 16
        else:
            st["cols"]["T"].pop()
        p.write_text(json.dumps(st), encoding="utf-8")
    log = io.StringIO()
    second = _service(art, ks, [], boot=2, engine_path=p, log=log)
    assert not second.resumed and second.engine.count == 0
    assert "저장한 엔진 상태를 쓰지 않는다" in log.getvalue()


def test_engine_state_roundtrip_is_exact(art, feed):
    """state_dict → JSON → load_state가 버퍼, CUSUM, 경보 상태를 그대로 되살린다."""
    ks, tele = feed
    svc = _service(art, ks, [])
    _play(svc, [(t, p) for t, p in tele if _minute(p) < ATTACK_AT + 40])
    st = json.loads(json.dumps(svc.engine.state_dict()))
    eng = StreamingDetector(art)
    eng.load_state(st)
    assert eng.alarm and eng.alarm_info == svc.engine.alarm_info
    assert json.dumps(eng.state_dict()) == json.dumps(svc.engine.state_dict())


def test_wall_clock_resume_fills_downtime(art, feed, tmp_path):
    ks, tele = feed
    p = tmp_path / "engine.json"
    first = _service(art, ks, [], engine_path=p)
    _play(first, [(t, p_) for t, p_ in tele if _minute(p_) < 60])
    first.save_engine()
    last = first.engine.last_bin_ts
    keys = {i: ks.get(i) for i in IDS[:2]}

    clock = {}

    def wall(now, out):
        clock["now"] = now
        return DetectorService(art, "lab01", "fr01", keys, Signer(IDS[3], ks.get(IDS[3]), 2),
                               publish=lambda t, p_, r: out.append((t, p_)), clock="wall", log=None,
                               now_ms=lambda: clock["now"], engine_path=p)

    out = []
    now = last + 3 * 60_000 + 20_000       # 마지막 처리 분 뒤 2분이 지나고 3분째 20초
    svc = wall(now, out)
    assert svc.resumed and svc.binner.next_min == last // 60_000 + 1
    svc.tick()
    assert svc.filler == 0                  # 꺼져 있던 분의 표본이 늦게 올 수 있어 90초는 기다린다 (#154)
    clock["now"] = last + 4 * 60_000 + 30_000
    svc.tick()                              # 꺼져 있던 2분을 빈 구간으로 닫는다
    assert svc.filler == 2 and svc.engine.count == first.engine.count + 2 and out == []

    svc = wall(last + 3 * 60 * 60_000, [])  # 3시간 뒤: 새로 시작
    assert not svc.resumed and svc.engine.count == 0
