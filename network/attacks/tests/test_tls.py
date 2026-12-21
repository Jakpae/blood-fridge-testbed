"""TLS(8883 전용) 브로커에 공격 봉투를 주입할 수 있는지 확인한다 (#105)."""
import shutil
import ssl
import subprocess
import threading
import time

import paho.mqtt.client as mqtt
import pytest

from emulator.testing import free_port, mosquitto, mosquitto_bin
from network.attacks.__main__ import main

LIVE = pytest.mark.skipif(not (mosquitto_bin() and shutil.which("openssl")),
                          reason="mosquitto(MOSQUITTO_BIN) 또는 openssl 없음")


def make_ca(d, name):
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", f"/CN={name}",
                    "-addext", "basicConstraints=critical,CA:TRUE", "-keyout", d / f"{name}.key",
                    "-out", d / f"{name}.crt"], check=True, capture_output=True)
    return d / f"{name}.crt"


@pytest.fixture
def tls_broker(tmp_path):
    """평문 포트(수신 확인용)와 TLS 포트를 함께 연 브로커. 인증서는 gateway/certs/make_certs.sh처럼 만든다."""
    ca = make_ca(tmp_path, "ca")
    subprocess.run(["openssl", "req", "-newkey", "rsa:2048", "-nodes", "-subj", "/CN=broker",
                    "-keyout", tmp_path / "server.key", "-out", tmp_path / "server.csr"], check=True, capture_output=True)
    (tmp_path / "ext").write_text("subjectAltName=DNS:localhost,IP:127.0.0.1\nextendedKeyUsage=serverAuth\n")
    subprocess.run(["openssl", "x509", "-req", "-in", tmp_path / "server.csr", "-CA", ca, "-CAkey", tmp_path / "ca.key",
                    "-CAcreateserial", "-days", "2", "-extfile", tmp_path / "ext", "-out", tmp_path / "server.crt"],
                   check=True, capture_output=True)
    port = free_port()
    conf = (f"listener {port} 127.0.0.1\ncafile {ca.as_posix()}\n"
            f"certfile {(tmp_path / 'server.crt').as_posix()}\nkeyfile {(tmp_path / 'server.key').as_posix()}\n")
    with mosquitto(tmp_path, extra_conf=conf) as plain:
        yield plain, port, ca


@LIVE
def test_injects_over_tls(tls_broker, capsys):
    plain, port, ca = tls_broker
    got, ready = [], threading.Event()
    sub = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    sub.on_connect = lambda c, *_: c.subscribe("bft/v1/#", qos=1)
    sub.on_subscribe = lambda *_: ready.set()
    sub.on_message = lambda c, u, m: got.append((m.topic, m.payload))
    sub.connect("127.0.0.1", plain)
    sub.loop_start()
    try:
        assert ready.wait(5)
        assert main(["--tls", "--cafile", str(ca), "--port", str(port)]) == 0
        sent = capsys.readouterr().out.count("보냄")
        deadline = time.monotonic() + 5
        while len(got) < sent and time.monotonic() < deadline:
            time.sleep(0.05)
    finally:
        sub.loop_stop()
        sub.disconnect()
    assert sent > 0 and len(got) == sent


@LIVE
def test_rejects_untrusted_broker_certificate(tls_broker, tmp_path):
    _, port, _ = tls_broker
    other = make_ca(tmp_path, "other")
    with pytest.raises(ssl.SSLCertVerificationError):
        main(["--tls", "--cafile", str(other), "--port", str(port)])


@pytest.mark.parametrize("extra,port", [([], ":1883,"), (["--tls", "--cafile", "ca.crt"], ":8883 (TLS),"),
                                        (["--tls", "--cafile", "ca.crt", "--port", "9001"], ":9001 (TLS),")])
def test_default_port_follows_tls(capsys, extra, port):
    assert main(["--dry-run", *extra]) == 0
    assert port in capsys.readouterr().err


@pytest.mark.parametrize("args", [["--tls"], ["--cafile", "ca.crt"]])
def test_tls_and_cafile_go_together(args):
    with pytest.raises(SystemExit):
        main(["--dry-run", *args])


def test_tls_does_not_relax_target_guard():
    with pytest.raises(ValueError):
        main(["--dry-run", "--tls", "--cafile", "ca.crt", "--host", "8.8.8.8"])
