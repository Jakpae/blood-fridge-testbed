"""사용자의 .env나 실행 중인 컨테이너 없이 Compose의 최종 포트 매핑을 검증한다."""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

GATEWAY = Path(__file__).resolve().parents[1]
LOCAL = "127.0.0.1"
LAB = "10.42.0.1"
DAEMONS = ("broker", "influx", "collector", "chrony")


@pytest.mark.parametrize("overlay", [None, "compose.plain.yaml", "compose.tls.yaml"])
def test_restart_policy(tmp_path, overlay):
    services = compose_services(tmp_path, overlay, "")
    for name in DAEMONS:
        assert services[name]["restart"] == "unless-stopped"
    assert services["cert-init"].get("restart", "no") == "no"
    assert services["buckets"]["restart"] == "on-failure:3"


def test_restart_policy_text():
    compose = (GATEWAY / "compose.yaml").read_text(encoding="utf-8")
    policies = {}
    for line in compose.split("\nservices:\n")[1].split("\nvolumes:\n")[0].splitlines():
        if line.startswith("  ") and not line.startswith("   ") and line.endswith(":"):
            service = line.strip()[:-1]
            policies[service] = None
        elif line.startswith("    restart:"):
            policies[service] = line.split(":", 1)[1].strip().strip('"')
    for name in DAEMONS:
        assert policies[name] == "unless-stopped"
    assert policies["cert-init"] is None
    assert policies["buckets"] == "on-failure:3"


@pytest.mark.parametrize("overlay,bind,plain,tls", [
    (None, None, LOCAL, LOCAL),
    (None, LAB, LOCAL, LAB),
    ("compose.plain.yaml", None, LOCAL, LOCAL),
    ("compose.plain.yaml", LAB, LAB, LAB),
    ("compose.tls.yaml", LAB, None, LAB),
])
def test_broker_bindings(tmp_path, overlay, bind, plain, tls):
    services = compose_services(tmp_path, overlay, f"BIND_IP={bind}\n" if bind else "")
    broker = services["broker"]
    assert broker["depends_on"]["cert-init"]["condition"] == "service_completed_successfully"
    assert services["cert-init"]["network_mode"] == "none"
    mounts = {v["target"]: v for v in broker["volumes"]}
    assert mounts["/mosquitto/data"]["source"] == "broker-data"
    assert mounts["/mosquitto/data"]["type"] == "volume"
    assert mounts["/certs/generated"]["read_only"]
    assert "/certs/private" not in mounts and "/certs" not in mounts
    expected = [(tls, 8883, 8883, "tcp")]
    if plain:
        expected.append((plain, 1883, 1883, "tcp"))
    ports = [(p["host_ip"], int(p["published"]), p["target"], p["protocol"]) for p in broker["ports"]]
    assert sorted(ports) == sorted(expected)
    assert broker["environment"]["BIND_IP"] == tls
    assert broker["environment"].get("MQTT_TLS_ONLY", "0") == ("0" if plain else "1")
    assert bool(services["collector"]["environment"].get("MQTT_CA")) == (plain is None)


@pytest.mark.parametrize("config,expected", [("", 123), ("NTP_PORT=", 123), ("NTP_PORT=11123", 11123)])
def test_chrony_host_port(tmp_path, config, expected):
    services = compose_services(tmp_path, None, config)
    port, = services["chrony"]["ports"]
    assert (port["host_ip"], int(port["published"]), port["target"], port["protocol"]) == (
        LOCAL, expected, 123, "udp")


def compose_services(tmp_path, overlay, config):
    if not shutil.which("docker"):
        pytest.skip("Docker Compose CLI 필요")
    env = {k: v for k, v in os.environ.items() if k not in ("BIND_IP", "NTP_PORT") and not k.startswith("COMPOSE_")}
    (tmp_path / ".env").write_text(config, encoding="utf-8")
    cmd = ["docker", "compose", "-p", "bft-ports"]
    for name in ["compose.yaml", overlay]:
        if name:
            shutil.copyfile(GATEWAY / name, tmp_path / name)
            cmd.extend(["-f", name])
    result = subprocess.run([*cmd, "config", "--format", "json"], cwd=tmp_path, env=env,
                            capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)["services"]


def test_broker_data_path():
    conf = (GATEWAY / "broker/mosquitto.conf").read_text(encoding="utf-8")
    location, = [line.split()[1] for line in conf.splitlines() if line.startswith("persistence_location ")]
    assert location.endswith("/")
    compose = (GATEWAY / "compose.yaml").read_text(encoding="utf-8")
    broker = compose.split("\n  broker:\n")[1].split("\n  influx:\n")[0]
    assert f"      - broker-data:{location[:-1]}" in broker.splitlines()
    assert "  broker-data:" in compose.split("\nvolumes:\n")[1].splitlines()
