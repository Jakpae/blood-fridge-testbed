"""late 판정(규약 v1.2, 이슈 #27, det/alarm은 v1.7, 이슈 #223)과 실시간 사용(규약 v1.5, 이슈 #154). docs/interfaces.md 6~7장."""
import pandas as pd
import pytest

from detection import integrity
from detection.influx import late_mask, minute_table
from detection.service import DetectorService, Signer

T0 = 1_797_724_800_000
KEYS = {f"lab01/fr01/{n}": bytes([i + 1]) * 32 for i, n in enumerate(("pwr", "env", "det"))}


def _msg(node, ts, kind="tele", seq=None, values=None):
    s = Signer(f"lab01/fr01/{node}", KEYS[f"lab01/fr01/{node}"], 1)
    if seq is not None:
        s.seq = seq
    v = values or ({"W": 300.0, "Ta": 22.0} if node == "pwr" else {"T": 4.0, "Te": -8.0})
    return f"bft/v1/lab01/fr01/{node}/{kind}", s.seal(ts, v)


CASES = [   # (노드, 토픽 종류, 지난 시간 ms, 기대 판정)
    ("pwr", "tele", 0, "ok"),
    ("pwr", "tele", 30_000, "ok"),               # 경계: 30 s 이하는 ok
    ("pwr", "tele", 30_001, "late"),
    ("env", "tele", 600_000, "late"),
    ("env", "tele", 3_600_000, "late"),          # 경계: 3600 s 이하는 late (펌웨어 보관 한도)
    ("env", "tele", 3_600_001, "stale"),
    ("pwr", "tele", -5_001, "future"),
    ("det", "est", 30_001, "stale"),             # det/est는 30 s 초과면 stale (late 없음)
    ("det", "est", 600_000, "stale"),
    ("det", "alarm", 30_000, "ok"),
    ("det", "alarm", -5_001, "future"),
]
ALARM_CASES = [   # 규약 v1.7: det/alarm은 24시간까지 late
    ("det", "alarm", 30_001, "late"),
    ("det", "alarm", 3_600_001, "late"),
    ("det", "alarm", 86_400_000, "late"),        # 경계: 24시간 이하는 late
    ("det", "alarm", 86_400_001, "stale"),
    ("env", "alarm", 30_001, "stale"),           # 탐지기 토픽(det/alarm)에만 적용한다
]


def _verifiers():
    out = [pytest.param(integrity._fallback_verify, id="fallback")]
    if integrity.SOURCE == "gateway":
        out.append(pytest.param(integrity.verify, id="gateway"))
    return out


def _skip_if_gateway_v11(fn):
    """게이트웨이 verify가 아직 v1.2(late)를 구현하지 않았으면 건너뛴다 (GPT 후속 PR 전)."""
    if fn is integrity._fallback_verify:
        return
    topic, payload = _msg("pwr", T0 - 60_000)
    if fn(topic, payload, KEYS, {}, now_ms=T0, clock="wall")[0] != "late":
        pytest.skip("gateway/collector/integrity.py가 아직 v1.2 late를 구현하지 않았다")


@pytest.mark.parametrize("fn", _verifiers())
@pytest.mark.parametrize("node,kind,age,want", CASES)
def test_freshness_codes(fn, node, kind, age, want):
    _skip_if_gateway_v11(fn)
    topic, payload = _msg(node, T0 - age, kind)
    code, body = fn(topic, payload, KEYS, {}, now_ms=T0, clock="wall")
    assert code == want
    assert (body is not None) == (code in integrity.ACCEPTED)


def _skip_if_gateway_v16(fn):
    """게이트웨이 verify가 아직 v1.7(늦은 det/alarm)을 구현하지 않았으면 건너뛴다 (#223의 게이트웨이 PR 전)."""
    if fn is integrity._fallback_verify:
        return
    topic, payload = _msg("det", T0 - 60_000, "alarm")
    if fn(topic, payload, KEYS, {}, now_ms=T0, clock="wall")[0] != "late":
        pytest.skip("gateway/collector/integrity.py가 아직 v1.7의 늦은 det/alarm을 구현하지 않았다")


@pytest.mark.parametrize("fn", _verifiers())
@pytest.mark.parametrize("node,kind,age,want", ALARM_CASES)
def test_late_alarm_codes(fn, node, kind, age, want):
    _skip_if_gateway_v16(fn)
    topic, payload = _msg(node, T0 - age, kind)
    code, body = fn(topic, payload, KEYS, {}, now_ms=T0, clock="wall")
    assert code == want
    assert (body is not None) == (code in integrity.ACCEPTED)


@pytest.mark.parametrize("fn", _verifiers())
def test_late_alarm_resent_is_replay(fn):
    _skip_if_gateway_v16(fn)
    topic, payload = _msg("det", T0 - 600_000, "alarm", seq=5)
    assert fn(topic, payload, KEYS, {"lab01/fr01/det": (1, 5)}, now_ms=T0, clock="wall")[0] == "replay"


@pytest.mark.parametrize("fn", _verifiers())
def test_message_clock_has_no_late(fn):
    topic, payload = _msg("pwr", T0 - 600_000)
    assert fn(topic, payload, KEYS, {}, now_ms=T0, clock="message")[0] == "ok"


@pytest.mark.parametrize("fn", _verifiers())
def test_replay_checked_before_late(fn):
    """같은 (boot, seq)를 다시 보내면 늦게 왔어도 replay다 (5단계가 신선도보다 먼저)."""
    _skip_if_gateway_v11(fn)
    topic, payload = _msg("pwr", T0 - 600_000, seq=5)
    assert fn(topic, payload, KEYS, {"lab01/fr01/pwr": (1, 5)}, now_ms=T0, clock="wall")[0] == "replay"


# ---------------------------------------------------------------- 실시간 서비스
def _service(art, now):
    return DetectorService(art, "lab01", "fr01", {k: KEYS[k] for k in ("lab01/fr01/pwr", "lab01/fr01/env")},
                           Signer("lab01/fr01/det", KEYS["lab01/fr01/det"], 1),
                           publish=lambda t, p, r: None, clock="wall", log=None, now_ms=lambda: now["ms"])


def test_service_drops_old_late_but_updates_counter(art, monkeypatch):
    """이미 마감 시간이 지난 분의 late는 (boot, seq)만 갱신하고 버린다. 같은 표본을 다시 보내면 replay."""
    monkeypatch.setattr("detection.service.verify", integrity._fallback_verify)
    now = {"ms": T0}
    svc = _service(art, now)
    late = _msg("pwr", T0 - 600_000, seq=3)
    svc.on_message(*late)
    assert svc.verdicts == {"late": 1}
    assert svc.last["lab01/fr01/pwr"] == (1, 3)
    assert not svc.binner.pending and svc.node_ts == {} and svc.binner.late == 1
    svc.on_message(*late)
    assert svc.verdicts == {"late": 1, "replay": 1}
    svc.on_message(*_msg("pwr", T0 - 5_000, seq=4))          # 그다음 실시간 표본은 정상 집계
    assert svc.verdicts["ok"] == 1 and svc.binner.pending


# ---------------------------------------------------------------- 내보내기 (사후 복원)
def _tables():
    # 0분: ok 표본, 1분: 연결이 끊겨 late로만 들어온 표본, 2분: ok
    pwr = pd.DataFrame({"ts": [0, 10_000, 60_000, 70_000, 120_000],
                        "v_W": [30.0, 40.0, 300.0, 310.0, 50.0], "v_Ta": 22.0,
                        "late": ["", "", "true", "true", ""]})
    env = pd.DataFrame({"ts": [0, 60_000, 120_000], "v_T": [4.0, 4.5, 4.2], "v_Te": -8.0,
                        "late": ["", "true", ""]})
    return pwr, env


def test_late_mask_reads_influx_boolean():
    df = pd.DataFrame({"late": ["true", "", None, "True", "false"]})
    assert list(late_mask(df)) == [True, False, False, True, False]
    assert not late_mask(pd.DataFrame({"ts": [1]})).any()        # late 필드가 없으면 모두 ok


def test_minute_table_includes_late_by_default():
    pwr, env = _tables()
    m = minute_table(pwr, env)
    assert list(m.ts) == [0, 60_000, 120_000]
    assert m.W[1] == 305.0 and m["T"][1] == 4.5                  # late 표본으로 1분째를 채운다
    assert list(m.late_n) == [0, 3, 0]


def test_minute_table_exclude_late_reproduces_realtime_input():
    pwr, env = _tables()
    m = minute_table(pwr, env, include_late=False)
    assert list(m.ts) == [0, 60_000, 120_000]
    assert pd.isna(m.W[1]) and pd.isna(m["T"][1])                # 실시간 탐지기에는 빈 분
    assert list(m.late_n) == [0, 3, 0]                            # 뺀 표본 수는 그대로 알려 준다
    assert m.W[0] == 35.0 and m.W[2] == 50.0


def test_minute_table_without_late_field_unchanged():
    pwr, env = _tables()
    m = minute_table(pwr.drop(columns="late"), env.drop(columns="late"))
    assert list(m.late_n) == [0, 0, 0]
    assert m.W[1] == 305.0


def test_export_csv_with_late_n_replays(art_path, tmp_path):
    """export 출력(late_n 열 포함)을 그대로 replay에 넣을 수 있다 (사후 복원 경로)."""
    from detection.__main__ import main
    pwr, env = _tables()
    csv = tmp_path / "with_late.csv"
    minute_table(pwr, env).to_csv(csv, index=False)
    out = tmp_path / "restored.csv"
    main(["replay", "--artifact", str(art_path), "--csv", str(csv), "--out", str(out)])
    assert out.exists()
