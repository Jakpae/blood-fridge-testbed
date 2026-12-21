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


@pytest.mark.parametrize("overlay,bind,plain,tls", [
    (None, None, LOCAL, LOCAL),
    (None, LAB, LOCAL, LAB),
    ("compose.plain.yaml", None, LOCAL, LOCAL),
    ("compose.plain.yaml", LAB, LAB, LAB),
    ("compose.tls.yaml", LAB, None, LAB),
])
def test_broker_bindings(tmp_path, overlay, bind, plain, tls):
    if not shutil.which("docker"):
        pytest.skip("Docker Compose CLI 필요")
    env = {k: v for k, v in os.environ.items() if k != "BIND_IP" and not k.startswith("COMPOSE_")}
    (tmp_path / ".env").write_text(f"BIND_IP={bind}\n" if bind else "", encoding="utf-8")
    cmd = ["docker", "compose", "-p", "bft-ports"]
    for name in ["compose.yaml", overlay]:
        if name:
            shutil.copyfile(GATEWAY / name, tmp_path / name)
            cmd.extend(["-f", name])
    result = subprocess.run([*cmd, "config", "--format", "json"], cwd=tmp_path, env=env,
                            capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert result.returncode == 0, result.stderr
    services = json.loads(result.stdout)["services"]
    broker = services["broker"]
    expected = [(tls, 8883, 8883, "tcp")]
    if plain:
        expected.append((plain, 1883, 1883, "tcp"))
    ports = [(p["host_ip"], int(p["published"]), p["target"], p["protocol"]) for p in broker["ports"]]
    assert sorted(ports) == sorted(expected)
    assert broker["environment"]["BIND_IP"] == tls
    assert broker["environment"].get("MQTT_TLS_ONLY", "0") == ("0" if plain else "1")
    assert bool(services["collector"]["environment"].get("MQTT_CA")) == (plain is None)
