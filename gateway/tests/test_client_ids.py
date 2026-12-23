"""임시 루프백 브로커에서 계정별 ID 거부와 정상 세션 보존을 확인한다."""
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from queue import Empty, Queue

import paho.mqtt.client as mqtt
import pytest

from broker.policy import policy

HOST = "127.0.0.1"
TOPIC = "bft/v1/lab01/fr01/pwr/tele"
POWER = "lab01-fr01-pwr"


@pytest.fixture
def broker_factory(tmp_path, monkeypatch):
    # LIVE와 Linux CI 모두 실제 게이트웨이 대신 이 시험의 새 계정과 빈 세션만 쓴다.
    if os.getenv("LIVE") != "1" and not os.getenv("MOSQUITTO_BIN"):
        pytest.skip("LIVE=1 또는 CI의 MOSQUITTO_BIN 필요")
    binary = shutil.which(os.getenv("MOSQUITTO_BIN") or "mosquitto")
    plugin = os.getenv("MOSQUITTO_DYNSEC") or next(Path("/usr/lib").glob("*/mosquitto_dynamic_security.so"), None)
    if not binary or not plugin:
        pytest.skip("로컬 Mosquitto와 Dynamic Security 플러그인 필요")
    monkeypatch.setenv("SITE", "lab01")
    monkeypatch.setenv("FRIDGES", "fr01")
    for user in ("FR01_ENV", "FR01_PWR", "FR01_GT", "FR01_DET", "COLLECTOR", "EVAL", "DASHBOARD"):
        monkeypatch.setenv("MQTT_" + user, secrets.token_hex(16))
    return lambda: run_broker(tmp_path, binary, plugin)


@pytest.fixture
def broker(broker_factory):
    with broker_factory() as port:
        yield port


@contextmanager
def run_broker(tmp_path, binary, plugin):
    (tmp_path / "policy.json").write_text(json.dumps(policy()), encoding="utf-8")
    conf = Path(__file__).resolve().parents[1] / "broker/mosquitto.conf"
    settings = {}
    for line in conf.read_text(encoding="utf-8").splitlines():
        key, _, value = line.partition(" ")
        if key in ("persistence", "persistence_location", "autosave_interval",
                   "max_queued_messages", "max_queued_bytes"):
            settings[key] = value
    assert settings == {
        "persistence": "true", "persistence_location": "/mosquitto/data/",
        "autosave_interval": "60", "max_queued_messages": "100000",
        "max_queued_bytes": "100000000",
    }
    settings["persistence_location"] = "./"
    with socket.socket() as sock:
        sock.bind((HOST, 0))
        port = sock.getsockname()[1]
    (tmp_path / "broker.conf").write_text(
        f"listener {port} {HOST}\nallow_anonymous false\nplugin {plugin}\n"
        "plugin_opt_config_file policy.json\n"
        + "".join(f"{key} {value}\n" for key, value in settings.items()), encoding="utf-8")
    with subprocess.Popen([binary, "-c", "broker.conf"], cwd=tmp_path) as proc:
        try:
            for _ in range(100):
                assert proc.poll() is None
                try:
                    with socket.create_connection((HOST, port), timeout=.2):
                        break
                except OSError:
                    time.sleep(.05)
            else:
                pytest.fail("임시 브로커 시작 시간 초과")
            yield port
        finally:
            proc.terminate()
            proc.wait(timeout=10)


@contextmanager
def session(port, user, identity, *, denied=False):
    connected, packets = Queue(), Queue()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, identity,
                         clean_session=user not in ("collector", "dashboard"),
                         reconnect_on_failure=False)
    client.username_pw_set(user, os.environ["MQTT_" + user.upper().replace("-", "_")])
    client.on_connect = lambda c, u, flags, reason, props: connected.put((reason.value, flags.session_present))
    client.on_subscribe = lambda c, u, mid, codes, props: packets.put(codes[0].value)
    client.on_message = lambda c, u, msg: packets.put(msg.payload)
    client.connect(HOST, port)
    client.loop_start()
    try:
        code, present = connected.get(timeout=5)
        assert code == (135 if denied else 0)
        yield client, packets, present
    finally:
        client.disconnect()
        client.loop_stop()


@pytest.mark.parametrize("account,expected", [("fr01-det", "구독 준비 완료"), ("eval", "구독 거절")])
def test_live_observe_authentication_and_acl(broker, account, expected):
    # eval은 인증에는 성공하지만 관측기의 두 tele 토픽을 구독할 수 없다.
    password = os.environ["MQTT_" + account.upper().replace("-", "_")]
    result = subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "network", "observe", "--username", account,
         "--clock", "wall", "--port", str(broker), "--seconds", "1"],
        cwd=Path(__file__).resolve().parents[2], env=dict(os.environ, BFT_OBSERVER_PASSWORD=password),
        capture_output=True, text=True, encoding="utf-8", timeout=15)
    assert result.returncode == (0 if account == "fr01-det" else 2), result.stderr
    assert expected in result.stderr


def test_live_power_connection_survives_wrong_account(broker):
    with session(broker, "fr01-pwr", POWER) as (power, _, _):
        with session(broker, "fr01-env", POWER, denied=True):
            pass
        # 자동 재접속 없이 원래 연결에서 PUBACK를 받아야 한다.
        ack = power.publish(TOPIC, b"connected", qos=1)
        ack.wait_for_publish(timeout=5)
        assert ack.is_published()


def test_live_offline_collector_keeps_queued_sample(broker):
    with session(broker, "collector", "gateway") as (collector, events, _):
        collector.subscribe(TOPIC, qos=1)
        assert events.get(timeout=5) == 1
    sample = secrets.token_bytes(12)
    with session(broker, "fr01-pwr", POWER) as (power, _, _):
        ack = power.publish(TOPIC, sample, qos=1)
        ack.wait_for_publish(timeout=5)
        assert ack.is_published()
    with session(broker, "fr01-env", "gateway", denied=True):
        pass
    with session(broker, "collector", "gateway") as (_, events, present):
        assert present
        assert events.get(timeout=5) == sample


@pytest.mark.skipif(sys.platform == "win32", reason="Windows의 terminate는 SIGTERM 정상 종료가 아니다")
def test_live_restart_restores_offline_sessions(broker_factory):
    readers = [("collector", "gateway"), ("dashboard", "bft-dashboard-bridge")]
    topic = "bft/v1/lab01/fr01/det/alarm"
    sample = secrets.token_bytes(12)
    with broker_factory() as port:
        for account, identity in readers:
            with session(port, account, identity) as (client, events, present):
                assert not present
                client.subscribe(topic, qos=1)
                assert events.get(timeout=5) == 1
        with session(port, "fr01-det", "det-lab01-fr01") as (publisher, _, _):
            ack = publisher.publish(topic, sample, qos=1)
            ack.wait_for_publish(timeout=5)
            assert ack.is_published()

    with broker_factory() as port:
        for account, identity in readers:
            with session(port, account, identity) as (_, events, present):
                assert present
                assert events.get(timeout=5) == sample
                with pytest.raises(Empty):
                    events.get(timeout=.5)
