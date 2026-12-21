"""공격 봉투가 게이트웨이 verify()에서 기대한 verdict로 막히는지 확인한다 (#32 완료 조건)."""
import secrets

import pytest

from emulator.envelope import seal
from network.attacks.craft import (
    clock_skew_attacks,
    injection_attacks,
    replay_attacks,
    stale_replay_attack,
)
from network.attacks.safety import guard_target

SITE, FRIDGE = "lab01", "fr01"
NODES = [f"{SITE}/{FRIDGE}/{n}" for n in ("pwr", "env")]
NOW = 1_797_724_800_000


@pytest.fixture
def keys():
    # 게이트웨이가 아는 실제 노드 키. 공격자는 이 값을 모른다.
    return {nid: secrets.token_bytes(32) for nid in NODES}


def test_injection_attacks_blocked(gateway_verify, keys):
    attacks = injection_attacks(SITE, FRIDGE, NOW)
    assert {a.name for a in attacks} == {"no_signature", "forged_signature", "unknown_node", "id_spoof",
                                         "no_tag", "bad_json", "non_ascii_tag"}
    for a in attacks:
        code, body = gateway_verify(a.topic, a.payload, keys, {}, now_ms=NOW, clock="wall")
        assert code == a.expected, f"{a.name}: {code} != {a.expected}"
        assert body is None


def test_replay_and_boot_rewind_blocked(gateway_verify, keys):
    nid = NODES[0]
    captured = seal(keys[nid], nid, boot=1, seq=5, ts_ms=NOW, values={"W": 300.0, "Ta": 22.0})
    last = {nid: (1, 5)}        # 게이트웨이가 이미 이 (boot, seq)를 받았다
    for a in replay_attacks({nid: captured}, NOW):
        code, _ = gateway_verify(a.topic, a.payload, keys, dict(last), now_ms=NOW, clock="wall")
        assert code == "replay", f"{a.name}: {code}"


def test_boot_rewind_after_reboot_blocked(gateway_verify, keys):
    """재부팅 뒤 과거 프레임 재전송: 마지막이 (2,0)인데 (1,9)를 보내면 replay."""
    nid = NODES[0]
    old = seal(keys[nid], nid, boot=1, seq=9, ts_ms=NOW, values={"W": 300.0, "Ta": 22.0})
    code, _ = gateway_verify(f"bft/v1/{nid}/tele", old, keys, {nid: (2, 0)}, now_ms=NOW, clock="wall")
    assert code == "replay"


def test_stale_replay_blocked(gateway_verify, keys):
    nid = NODES[1]
    old_ts = NOW - 3_600_001        # 3600초를 넘긴 프레임
    frame = seal(keys[nid], nid, boot=1, seq=0, ts_ms=old_ts, values={"T": 4.0})
    a = stale_replay_attack(nid, frame)
    code, body = gateway_verify(a.topic, a.payload, keys, {}, now_ms=NOW, clock="wall")
    assert code == "stale" and body is None
    # 게이트웨이가 이미 받은 프레임이면 신선도보다 순번 검사가 먼저다.
    code, _ = gateway_verify(a.topic, a.payload, keys, {nid: (1, 0)}, now_ms=NOW, clock="wall")
    assert code == "replay"


def test_delayed_replay_within_hour_is_late_not_blocked(gateway_verify, keys):
    """30초~1시간 지연은 거부가 아니라 late 수용이다 (규약 v1.2). 경계 확인."""
    nid = NODES[1]
    frame = seal(keys[nid], nid, boot=1, seq=0, ts_ms=NOW - 600_000, values={"T": 4.0})
    code, _ = gateway_verify(f"bft/v1/{nid}/tele", frame, keys, {}, now_ms=NOW, clock="wall")
    assert code == "late"


def test_injection_attacks_blocked_by_detector_fallback(keys):
    """탐지기 대체 검증도 같은 verdict로 막는다 (비ASCII 태그에서 예외로 멈추지 않는다, #78)."""
    from detection.integrity import _fallback_verify
    for a in injection_attacks(SITE, FRIDGE, NOW):
        assert _fallback_verify(a.topic, a.payload, keys, {}, now_ms=NOW, clock="wall") == (a.expected, None), a.name


def test_clock_skew_blocked_without_touching_counters(gateway_verify, keys):
    """시계가 틀어진 정상 노드: 서명은 맞지만 future / stale로 막히고, 거부라서 (boot, seq)는 그대로다."""
    for nid in NODES:
        attacks = clock_skew_attacks(nid, keys[nid], NOW)
        assert [a.name for a in attacks] == ["future_ts", "past_stale"]
        last = {nid: (3, 100)}
        for a in attacks:
            code, body = gateway_verify(a.topic, a.payload, keys, last, now_ms=NOW, clock="wall")
            assert code == a.expected and body is None, f"{a.name}: {code}"
        assert last == {nid: (3, 100)}
        # 같은 봉투를 서명만 바꾸면 auth_fail (키 없는 공격자는 future까지 가지 못한다)
        bogus = clock_skew_attacks(nid, b"\x00" * 32, NOW)[0]
        assert gateway_verify(bogus.topic, bogus.payload, keys, {}, now_ms=NOW, clock="wall")[0] == "auth_fail"


def test_cli_clock_skew_needs_keys_file():
    from network.attacks.__main__ import main
    with pytest.raises(SystemExit):
        main(["--dry-run", "--clock-skew"])


def test_cli_dry_run_clock_skew(tmp_path, capsys):
    from emulator.keys import keygen_lines
    from network.attacks.__main__ import main
    kf = tmp_path / "k.env"
    kf.write_text("\n".join(keygen_lines(NODES)), encoding="utf-8")
    assert main(["--dry-run", "--clock-skew", "--keys-file", str(kf)]) == 0
    out = capsys.readouterr().out
    assert out.count("future_ts") == 2 and "past_stale" in out


# ---------------------------------------------------------------- 안전장치
@pytest.mark.parametrize("host,expect", [
    ("localhost", "127.0.0.1"), ("127.0.0.1", "127.0.0.1"),
    ("10.42.0.1", "10.42.0.1"), ("10.42.0.255", "10.42.0.255"),
])
def test_guard_allows_local_and_isolated(host, expect):
    assert guard_target(host) == expect


@pytest.mark.parametrize("host", [
    "8.8.8.8", "10.43.0.1", "192.168.0.5", "broker.example.com", "169.254.0.1", "0.0.0.0",
])
def test_guard_rejects_external(host):
    with pytest.raises(ValueError):
        guard_target(host)


def test_cli_dry_run_lists_attacks(capsys):
    from network.attacks.__main__ import main
    assert main(["--dry-run", "--host", "localhost"]) == 0
    out = capsys.readouterr()
    assert "forged_signature" in out.out and "auth_fail" in out.out


def test_cli_dry_run_rejects_external_target():
    from network.attacks.__main__ import main
    with pytest.raises(ValueError):
        main(["--dry-run", "--host", "8.8.8.8"])


def test_cli_replays_have_true_expectations(gateway_verify, keys, monkeypatch, capsys):
    """명령줄 도구가 적는 기대 verdict는 게이트웨이가 원본을 받은 상태의 실제 판정과 같아야 한다."""
    from network.attacks import __main__ as cli
    grabbed = {nid: seal(keys[nid], nid, boot=3, seq=7, ts_ms=NOW, values={"T": 4.0}) for nid in NODES}
    sent = []

    class Client:
        def __init__(self, *a, **k):
            pass

        def __getattr__(self, name):
            return lambda *a, **k: None

        def publish(self, topic, payload, qos):
            sent.append((topic, payload))
            return type("Info", (), dict(wait_for_publish=lambda s, t: None, is_published=lambda s: True))()

    monkeypatch.setattr(cli.mqtt, "Client", Client)
    monkeypatch.setattr(cli, "capture", lambda *a: grabbed)
    assert cli.main(["--capture-seconds", "1"]) == 0
    expected = [line.split("기대")[1].split()[0] for line in capsys.readouterr().out.splitlines()]
    last = {nid: (3, 7) for nid in NODES}
    codes = [gateway_verify(t, p, keys, dict(last), now_ms=NOW, clock="wall")[0] for t, p in sent]
    assert codes == expected and codes.count("replay") == 2 * len(NODES)


@pytest.mark.parametrize("username, expected", [
    ("fr01-pwr", "lab01-fr01-pwr"), ("fr02-env", "lab01-fr02-env"), ("fr01-gt", "emu-lab01-fr01-gt"),
    ("fr01-det", "det-lab01-fr01"), ("collector", "gateway"), ("eval", "eval"),
    ("dashboard", "bft-dashboard-bridge")])
def test_account_client_id(username, expected):
    """게이트웨이가 계정마다 정한 ID를 쓴다 (#135). 다른 ID로는 접속이 거부된다."""
    from network.attacks.__main__ import account_client_id

    assert account_client_id("lab01", username) == expected
