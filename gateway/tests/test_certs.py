"""임시 CA로 최초 발급, 재기동, 만료 확인과 갱신을 검증한다."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "certs" / "make_certs.sh"


@pytest.fixture
def issue(tmp_path):
    if not shutil.which("sh") or not shutil.which("openssl"):
        pytest.skip("sh와 OpenSSL 필요")
    shutil.copyfile(SCRIPT, tmp_path / SCRIPT.name)

    def run(action, *, ok=True, ip="127.0.0.1"):
        result = subprocess.run(["sh", SCRIPT.name, action], cwd=tmp_path, check=False,
                                env=dict(os.environ, BIND_IP=ip), capture_output=True,
                                text=True, encoding="utf-8", timeout=45)
        assert (result.returncode == 0) == ok, result.stderr
        return result

    return run


def test_ca_separation_and_renewal(tmp_path, issue):
    issue("init")
    public = tmp_path / "generated"
    private = tmp_path / "private" / "ca.key"
    assert private.is_file() and not (public / "ca.key").exists()
    ca = (public / "ca.crt").read_bytes()
    before = (public / "server.crt").read_bytes()
    issue("init")
    assert (public / "server.crt").read_bytes() == before
    for action in ("check", "init"):
        assert "BIND_IP=10.42.0.1" in issue(action, ip="10.42.0.1").stderr
    assert (public / "server.crt").read_bytes() == before
    private.rename(tmp_path / "offline.key")
    issue("check")
    issue("init")
    issue("renew", ok=False)
    assert (public / "server.crt").read_bytes() == before
    (tmp_path / "offline.key").rename(private)
    old_key = (public / "server.key").read_bytes()
    assert "BIND_IP=" not in issue("renew", ip="10.42.0.1").stderr
    assert "BIND_IP=" not in issue("check", ip="10.42.0.1").stderr
    assert (public / "ca.crt").read_bytes() == ca
    assert (public / "server.crt").read_bytes() != before
    subprocess.run(["openssl", "verify", "-verify_ip", "10.42.0.1", "-CAfile", "generated/ca.crt",
                    "generated/server.crt"], cwd=tmp_path, check=True)
    (public / "server.key").write_bytes(old_key)
    for action in ("check", "init"):
        assert "일치하지 않습니다" in issue(action, ok=False).stderr


def test_interrupted_ca_key_is_preserved(tmp_path, issue):
    private = tmp_path / "private"
    private.mkdir()
    key = private / "ca.key"
    key.write_bytes(b"interrupted")
    issue("init", ok=False)
    assert key.read_bytes() == b"interrupted"
    assert not (tmp_path / "generated/ca.crt").exists()


def test_expiry_and_legacy_key(tmp_path, issue):
    issue("init")
    private = tmp_path / "private" / "ca.key"
    legacy = tmp_path / "generated" / "ca.key"
    private.rename(legacy)
    issue("init", ok=False)
    issue("check", ok=False)
    legacy.rename(private)
    subprocess.run(["openssl", "req", "-new", "-key", "generated/server.key",
                    "-subj", "/CN=broker", "-out", "short.csr"], cwd=tmp_path, check=True)
    for days in (1, 0):
        subprocess.run(["openssl", "x509", "-req", "-in", "short.csr", "-CA", "generated/ca.crt",
                        "-CAkey", "private/ca.key", "-set_serial", "42", "-days", str(days),
                        "-out", "short.crt"], cwd=tmp_path, check=True)
        (tmp_path / "short.crt").replace(tmp_path / "generated" / "server.crt")
        if days:
            assert "30일" in issue("check").stderr
        else:
            issue("check", ok=False)
            issue("init", ok=False)
    issue("renew")
    issue("check")


def test_esp32_dns_san_and_legacy_warning(tmp_path, issue):
    ip = "10.42.0.1"
    cert = tmp_path / "generated" / "server.crt"
    assert "DNS:" not in issue("init", ip="").stderr
    assert "DNS:127.0.0.1" in subprocess.check_output(
        ["openssl", "x509", "-in", str(cert), "-noout", "-ext", "subjectAltName"], text=True
    )

    # IP 검증은 통과하지만 앞부분만 같은 다른 DNS 항목이 있는 기존 인증서다.
    (tmp_path / "legacy.ext").write_text(
        "subjectAltName=DNS:broker,DNS:localhost,IP:127.0.0.1,IP:10.42.0.1,DNS:10.42.0.10\n",
        encoding="ascii",
    )
    subprocess.run(["openssl", "req", "-new", "-key", "generated/server.key",
                    "-subj", "/CN=broker", "-out", "legacy.csr"], cwd=tmp_path, check=True)
    subprocess.run(["openssl", "x509", "-req", "-in", "legacy.csr", "-CA", "generated/ca.crt",
                    "-CAkey", "private/ca.key", "-set_serial", "43", "-days", "365",
                    "-extfile", "legacy.ext", "-out", str(cert)], cwd=tmp_path, check=True)
    before = cert.read_bytes()
    for action in ("check", "init"):
        warning = issue(action, ip=ip).stderr
        assert f"DNS:{ip} " in warning and "갱신" in warning
        assert "BIND_IP=" not in warning
        assert cert.read_bytes() == before
    assert "DNS:" not in issue("renew", ip=ip).stderr
    assert "DNS:" not in issue("check", ip=ip).stderr
    san = subprocess.check_output(
        ["openssl", "x509", "-in", str(cert), "-noout", "-ext", "subjectAltName"], text=True
    )
    assert {f"DNS:{ip}", f"IP Address:{ip}"} <= set(san.splitlines()[1].strip().split(", "))
