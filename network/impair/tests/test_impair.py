"""tc netem 래퍼: 시나리오 검증, 명령 생성, 안전장치, dry-run 적용·복원 (#32)."""
from pathlib import Path

import pytest

from network.impair.netem import apply_cmd, clear_cmd, impairment, netem_args
from network.impair.safety import guard_interface
from network.impair.scenario import NetemScenario

SCENARIOS = Path(__file__).resolve().parents[1] / "scenarios"


def scn(**kw):
    base = {"interface": "bft0", "allow": ["bft0"]}
    base.update(kw)
    return NetemScenario.from_dict(base)


# ---------------------------------------------------------------- 시나리오 파일
@pytest.mark.parametrize("name,loss", [
    ("loss_00", 0), ("loss_01", 1), ("loss_05", 5), ("loss_10", 10), ("loss_20", 20),
])
def test_loss_sweep_files_parse(name, loss):
    s = NetemScenario.load(SCENARIOS / f"{name}.yaml")
    assert s.loss_pct == loss and s.interface == "bft0" and "bft0" in s.allow


def test_delay_edge_file_parses():
    s = NetemScenario.load(SCENARIOS / "delay_freshness_edge.yaml")
    assert s.delay_ms == 20000 and s.jitter_ms == 5000


@pytest.mark.parametrize("bad", [
    {"loss_pct": 101}, {"loss_pct": -1}, {"delay_ms": -5},
    {"jitter_ms": 10, "delay_ms": 0}, {"loss_pct": True}, {"interface": ""},
    {"allow": "bft0"},
])
def test_scenario_rejects_bad_values(bad):
    with pytest.raises(ValueError):
        scn(**bad)


def test_scenario_rejects_unknown_key(tmp_path):
    f = tmp_path / "s.yaml"
    f.write_text("interface: bft0\nallow: [bft0]\nbandwidth: 10\n", encoding="utf-8")
    with pytest.raises(ValueError):
        NetemScenario.load(f)


# ---------------------------------------------------------------- 명령 생성
def test_netem_args_build():
    assert netem_args(scn(loss_pct=5)) == ["loss", "5%"]
    assert netem_args(scn(delay_ms=200, jitter_ms=50)) == ["delay", "200ms", "50ms"]
    assert netem_args(scn(loss_pct=2.5, delay_ms=1000)) == ["loss", "2.5%", "delay", "1000ms"]
    assert netem_args(scn()) == []


def test_apply_cmd_control_group_uses_zero_delay():
    assert apply_cmd(scn()) == ["tc", "qdisc", "replace", "dev", "bft0", "root", "netem", "delay", "0ms"]
    assert apply_cmd(scn(loss_pct=10))[-2:] == ["loss", "10%"]


def test_commands_pass_interface_as_argv_not_shell():
    # 인터페이스는 argv 원소로만 들어간다 (셸 해석 없음)
    assert clear_cmd("bft0") == ["tc", "qdisc", "del", "dev", "bft0", "root"]


# ---------------------------------------------------------------- 안전장치
def test_guard_requires_allowlist():
    with pytest.raises(ValueError):
        guard_interface("bft0", [], run=_fake_route(None))


def test_guard_rejects_not_in_allowlist():
    with pytest.raises(ValueError):
        guard_interface("bft0", ["other0"], run=_fake_route(None))


@pytest.mark.parametrize("name", ["eth0", "wlan0", "enp3s0", "eno1", "wlp2s0", "ens33"])
def test_guard_rejects_physical_names_even_if_allowed(name):
    with pytest.raises(ValueError):
        guard_interface(name, [name], run=_fake_route(None))


def test_guard_rejects_default_route_interface():
    with pytest.raises(ValueError, match="기본 경로"):
        guard_interface("bft0", ["bft0"], run=_fake_route("bft0"))


@pytest.mark.parametrize("name", ["bad name", "bft0;rm", "a/b", "x$(id)"])
def test_guard_rejects_shell_metachars(name):
    with pytest.raises(ValueError):
        guard_interface(name, [name], run=_fake_route(None))


def test_guard_allows_isolated_interface():
    assert guard_interface("bft0", ["bft0"], run=_fake_route("eth0")) == "bft0"


# ---------------------------------------------------------------- dry-run 적용·복원
def test_impairment_dry_run_records_apply_and_clear():
    calls = []
    with impairment(scn(loss_pct=5), run=_record(calls), dry_run=True) as log:
        assert log == [["tc", "qdisc", "replace", "dev", "bft0", "root", "netem", "loss", "5%"]]
    assert log[-1] == ["tc", "qdisc", "del", "dev", "bft0", "root"]
    assert calls == []            # dry-run은 실제로 실행하지 않는다


def test_impairment_applies_and_restores_on_exit():
    calls = []
    run = _record(calls, route="eth0")
    with impairment(scn(loss_pct=10), run=run):
        pass
    kinds = [c[2] for c in calls if c[:2] == ["tc", "qdisc"]]
    assert kinds == ["replace", "del"]        # 적용 후 반드시 복원


def test_impairment_restores_even_if_body_raises():
    calls = []
    with pytest.raises(RuntimeError, match="boom"):
        with impairment(scn(loss_pct=10), run=_record(calls, route="eth0")):
            raise RuntimeError("boom")
    assert any(c[:3] == ["tc", "qdisc", "del"] for c in calls)


def test_impairment_rejects_external_interface_before_running():
    calls = []
    with pytest.raises(ValueError):
        with impairment(scn(interface="eth0", allow=["eth0"]), run=_record(calls)):
            pass
    assert calls == []            # 거부되면 아무 명령도 실행하지 않는다


# ---------------------------------------------------------------- CLI
def test_cli_dry_run(capsys):
    from network.impair.__main__ import main
    assert main([str(SCENARIOS / "loss_05.yaml"), "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "netem loss 5%" in out and "del dev bft0 root" in out


def test_cli_rejects_external_interface(capsys):
    from network.impair.__main__ import main
    assert main([str(SCENARIOS / "loss_05.yaml"), "--interface", "eth0",
                 "--allow", "eth0", "--dry-run"]) == 2
    assert "오류" in capsys.readouterr().err


# ---------------------------------------------------------------- 도우미
class _Result:
    def __init__(self, rc=0, out="", err=""):
        self.returncode, self.stdout, self.stderr = rc, out, err


def _fake_route(dev):
    def run(argv, **kw):
        if argv[:3] == ["ip", "-o", "route"]:
            return _Result(out=f"default via 10.0.0.1 dev {dev}" if dev else "")
        return _Result()
    return run


def _record(calls, route=None):
    def run(argv, **kw):
        if argv[:3] == ["ip", "-o", "route"]:
            return _Result(out=f"default via 10.0.0.1 dev {route}" if route else "")
        calls.append(argv)
        return _Result()
    return run
