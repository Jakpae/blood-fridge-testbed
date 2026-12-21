"""에뮬레이터 메시지 → DetectorService (MQTT 없이) → det/est, det/alarm."""
import json

from detection.integrity import verify
from detection.service import DetectorService, Signer
from emulator.keys import KeyStore, keygen_lines
from emulator.publishers import CollectPublisher
from emulator.runner import VirtualFridge, run
from emulator.scenario import AttackSpec, build_scenario
from emulator.state import BootCounter

T0 = 1_797_724_800_000
IDS = [f"lab01/fr01/{n}" for n in ("pwr", "env", "gt", "det")]


def test_emulator_to_detector_raises_alarm(art, tmp_path):
    kf = tmp_path / "k.env"
    kf.write_text("\n".join(keygen_lines(IDS)), encoding="utf-8")
    ks = KeyStore(kf)
    # 냉장고 0번 물리값, 공격(offset)은 250분째부터
    df = build_scenario(330, seed=2026, attack=AttackSpec("offset", 250))
    fr = VirtualFridge("lab01", "fr01", df, ks, BootCounter(tmp_path))
    pub = CollectPublisher()
    run([fr], pub, T0, speed=0, log=None)

    out = []
    keys = {i: ks.get(i) for i in IDS[:2]}
    svc = DetectorService(art, "lab01", "fr01", keys, Signer("lab01/fr01/det", ks.get(IDS[3]), 1),
                          publish=lambda t, p, r: out.append((t, p)), clock="message", log=None)
    for m in pub.messages:
        if m.topic.endswith(("pwr/tele", "env/tele")):
            svc.on_message(m.topic, m.payload)
    assert svc.verdicts == {"ok": 2 * 330 * 6}

    est = [(t, p) for t, p in out if t.endswith("/det/est")]
    assert len(est) >= 325          # 마지막 구간은 다음 메시지가 없어서 닫히지 않는다
    det_keys = {IDS[3]: ks.get(IDS[3])}
    last = {}
    for t, p in out:                # 발행 순서대로 검증해야 seq가 증가한다
        code, body = verify(t, p, det_keys, last, clock="message")
        assert code == "ok"
        last[body["id"]] = (body["boot"], body["seq"])
    alarms = [json.loads(json.loads(p)["body"])["v"] for t, p in out if t.endswith("/det/alarm")]
    starts = [a for a in alarms if a["event"] == "start"]
    assert starts, "공격을 넣었는데 경보가 없다"
    first = json.loads(json.loads(est[0][1])["body"])["v"]
    assert set(first) >= {"bin_ts", "T_rep", "T_est", "state", "scores", "alarm"}
    onset_min = (starts[0]["onset_ts"] - T0) // 60_000
    assert 240 <= onset_min <= 260


# ---------------------------------------------------------------- 도착 순서 (#17 리뷰)
def _messages(tmp_path, n_min=40, attack=None):
    kf = tmp_path / "k.env"
    kf.write_text("\n".join(keygen_lines(IDS)), encoding="utf-8")
    ks = KeyStore(kf)
    df = build_scenario(n_min, seed=7, attack=attack)
    pub = CollectPublisher()
    run([VirtualFridge("lab01", "fr01", df, ks, BootCounter(tmp_path))], pub, T0, speed=0, log=None)
    tele = [(m.topic, m.payload) for m in pub.messages if m.topic.endswith(("pwr/tele", "env/tele"))]
    return ks, tele


def _service(art, ks, out, **kw):
    keys = {i: ks.get(i) for i in IDS[:2]}
    return DetectorService(art, "lab01", "fr01", keys, Signer(IDS[3], ks.get(IDS[3]), 1),
                           publish=lambda t, p, r: out.append((t, p)), clock="message", log=None, **kw)


def _est(out):
    return [json.loads(json.loads(p)["body"])["v"] for t, p in out if t.endswith("/det/est")]


def _reorder(tele, lead_ticks):
    """pwr를 lead_ticks틱(10초 단위) 먼저 보낸 것처럼 섞는다. 노드별 순서는 유지."""
    pwr = [m for m in tele if "/pwr/" in m[0]]
    env = [m for m in tele if "/env/" in m[0]]
    out = pwr[:lead_ticks]
    for i, e in enumerate(env):
        out.append(e)
        if i + lead_ticks < len(pwr):
            out.append(pwr[i + lead_ticks])
    return out


def test_node_lead_does_not_drop_samples(art, tmp_path):
    """한 노드가 3분 앞서 도착해도 다른 노드의 정상 표본을 late로 버리지 않고, 결과가 순서대로 받은 것과 같다."""
    ks, tele = _messages(tmp_path)
    ref_out, out = [], []
    ref = _service(art, ks, ref_out)
    for m in tele:
        ref.on_message(*m)
    ref.finish()
    svc = _service(art, ks, out)
    for m in _reorder(tele, 18):          # pwr가 3분 앞섬
        svc.on_message(*m)
    svc.finish()
    assert svc.binner.late == 0
    assert _est(out) == _est(ref_out)
    assert len(_est(out)) == 40           # finish()로 마지막 분까지


def test_minute_boundary_50_to_00(art, tmp_path):
    """env의 :50 표본이 pwr의 다음 분 :00 표본보다 늦게 와도 late가 아니다."""
    ks, tele = _messages(tmp_path, n_min=5)
    svc = _service(art, ks, [])
    for m in _reorder(tele, 1):
        svc.on_message(*m)
    assert svc.binner.late == 0


def test_stalled_node_does_not_block_forever(art, tmp_path):
    """env가 멈추면(stall_s 동안 메시지 없음) 기다리지 않고 pwr 기준으로 닫는다 (T는 결측으로 처리)."""
    ks, tele = _messages(tmp_path, n_min=20)
    t = {"now": 0.0}
    out = []
    svc = _service(art, ks, out, stall_s=10, monotonic=lambda: t["now"])
    env = [m for m in tele if "/env/" in m[0]]
    pwr = [m for m in tele if "/pwr/" in m[0]]
    for m in env[:6]:                     # env는 첫 1분만 오고 멈춘다
        svc.on_message(*m)
    for m in pwr[:60]:                    # 벽시계 5초 사이: env를 아직 기다린다
        svc.on_message(*m)
    assert len(_est(out)) == 0
    t["now"] = 15                         # env가 15초째 조용함 → 멈춘 것으로 본다
    svc.tick()
    for m in pwr[60:]:
        svc.on_message(*m)
    est = _est(out)
    # env가 오지 않는 분은 grace를 다 기다린다: pwr 마지막 ts(19:50) - 90초 → 0~17분이 닫힌다
    assert len(est) == 18
    assert "T_rep" in est[0] and all("T_rep" not in e for e in est[1:])
    assert svc.binner.late == 0


def test_memory_cap_closes_when_lag_is_huge(art, tmp_path):
    """벽시계로는 살아 있어도 메시지 시각 차이가 stall_ms를 넘으면 닫는다."""
    ks, tele = _messages(tmp_path, n_min=20)
    out = []
    svc = _service(art, ks, out, stall_ms=5 * 60_000)
    for m in _reorder(tele, 6 * 12):      # pwr가 12분 앞섬
        svc.on_message(*m)
    assert len(_est(out)) > 0


def test_idle_close_flushes_last_minute(art, tmp_path):
    """message 시계에서 메시지가 idle_close_s 동안 없으면 남은 구간을 닫는다."""
    ks, tele = _messages(tmp_path, n_min=3)
    t = {"now": 0.0}
    out = []
    svc = _service(art, ks, out, idle_close_s=30, monotonic=lambda: t["now"])
    for m in tele:
        svc.on_message(*m)
    n = len(_est(out))
    assert n < 3
    t["now"] = 10
    svc.tick()
    assert len(_est(out)) == n            # 아직 기다린다
    t["now"] = 31
    svc.tick()
    assert len(_est(out)) == 3


def test_counters_survive_restart(art, tmp_path):
    """재시작 후에도 이미 받은 (boot, seq)를 replay로 거부한다 (#17 리뷰 권장)."""
    ks, tele = _messages(tmp_path, n_min=3)
    path = tmp_path / "det" / "last.json"
    first = _service(art, ks, [], last_path=path)
    for m in tele[:24]:                 # 2분치
        first.on_message(*m)
    first.finish()
    again = _service(art, ks, [], last_path=path)
    again.on_message(*tele[0])
    assert again.verdicts == {"replay": 1}
    for m in tele[24:]:
        again.on_message(*m)
    assert again.verdicts["ok"] == len(tele) - 24


# ---------------------------------------------------------------- wall 모드 종료 (#17 재리뷰)
def _ts(payload) -> int:
    return json.loads(json.loads(payload)["body"])["ts"]


def _wall_service(art, ks, out, clock):
    keys = {i: ks.get(i) for i in IDS[:2]}
    return DetectorService(art, "lab01", "fr01", keys, Signer(IDS[3], ks.get(IDS[3]), 1),
                           publish=lambda t, p, r: out.append((t, p)), clock="wall", log=None,
                           now_ms=lambda: clock["now"])


def _det_verdicts(ks, out, now_ms):
    det_keys = {IDS[3]: ks.get(IDS[3])}
    last, codes = {}, []
    for t, p in out:
        code, body = verify(t, p, det_keys, last, now_ms=now_ms, clock="wall")
        codes.append(code)
        if body:
            last[body["id"]] = (body["boot"], body["seq"])
    return codes


def test_wall_finish_does_not_publish_unfinished_minute(art, tmp_path):
    """분 시작 후 0·10·20초 표본을 25초에 받고 끝내면, 그 분은 발행하지 않는다 (미래 시각 future 방지)."""
    ks, tele = _messages(tmp_path, n_min=2)
    clock = {"now": T0}
    out = []
    svc = _wall_service(art, ks, out, clock)
    for m in tele:
        if _ts(m[1]) < T0 + 60_000 + 30_000:        # 0분 전체 + 1분의 0·10·20초
            clock["now"] = _ts(m[1]) + 1_000
            svc.on_message(*m)
    clock["now"] = T0 + 60_000 + 25_000
    svc.tick()
    svc.finish()
    est = [p for t, p in out if t.endswith("/det/est")]
    assert [_ts(p) for p in est] == [T0 + 60_000]     # 0분만 (구간 끝 = 1분 00초)
    assert all(_ts(p) <= clock["now"] for _, p in out)
    assert set(_det_verdicts(ks, out, clock["now"])) == {"ok"}


def test_wall_finish_after_grace_publishes_minute(art, tmp_path):
    """표본이 덜 온 분은 끝난 뒤 90초(grace)가 지나야 마감한다. 그때는 발행 시각으로 서명해 stale이 되지 않는다 (#154)."""
    ks, tele = _messages(tmp_path, n_min=2)
    clock = {"now": T0}
    out = []
    svc = _wall_service(art, ks, out, clock)
    for m in tele:
        if _ts(m[1]) < T0 + 60_000 + 30_000:
            clock["now"] = _ts(m[1]) + 1_000
            svc.on_message(*m)
    clock["now"] = T0 + 120_000 + 89_000
    svc.finish()
    assert [_ts(p) for t, p in out if t.endswith("/det/est")] == [T0 + 60_000]
    clock["now"] = T0 + 120_000 + 90_000
    svc.finish()
    est = [p for t, p in out if t.endswith("/det/est")]
    assert [_ts(p) for p in est] == [T0 + 60_000, clock["now"]]
    assert _det_verdicts(ks, out[-1:], clock["now"]) == ["ok"]
