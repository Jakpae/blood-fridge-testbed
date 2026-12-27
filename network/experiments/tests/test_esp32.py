"""ESP32 기록 해석, 전력 구간 맞추기, 브로커 주소 제한 (#230). 보드 없이 합성 기록으로 확인한다."""
import csv
import os
import shutil
import subprocess

import numpy as np
import pytest

from network.experiments import esp32
from network.experiments.__main__ import main

SIGN = {"plain": 0, "hmac": 200, "tls": 0, "hmac_tls": 210}
CONNECT = {"plain": 9_000, "hmac": 9_500, "tls": 900_000, "hmac_tls": 905_000}
POWER = {"plain": 10, "hmac": 12, "tls": 20, "hmac_tls": 22}      # paced에서 더 쓰는 전류(mA)


def log_lines(trials=3, samples=25, reconnects=20):
    conn, msg, phase = [], [], []
    for t in range(1, trials + 1):
        for order, mode in enumerate(esp32.MODES, 1):
            conn.append(f"BENCH,conn,persistent,{t},{order},{mode},{CONNECT[mode] + t},200000,150000")
            msg += [f"BENCH,msg,{t},{order},{mode},{i},180,300,{SIGN[mode]},{5000 + 10 * t + i}"
                    for i in range(1, samples + 1)]
    for t in range(1, reconnects + 1):
        conn += [f"BENCH,conn,reconnect,{t},{o},{m},{CONNECT[m] + t},200000,150000"
                 for o, m in enumerate(esp32.MODES, 1)]
    now = 100_000
    for order, mode in enumerate(esp32.MODES, 1):
        phase += [f"BENCH,phase,1,{order},{mode},idle,{now},{now + 3000},0",
                  f"BENCH,phase,1,{order},{mode},paced,{now + 3000},{now + 9000},60"]
        now += 10_000
    return ["BENCH,meta,1,bench-1,240,v4.4.7,2026,-55", *conn, *msg, *phase,
            f"BENCH,done,{len(conn)},{len(msg)},{len(phase)},0"]


def write(path, lines, encoding="utf-8"):
    path.write_text("\n".join(["부팅 잡음", *lines]), encoding=encoding)
    return path


def table(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


@pytest.mark.parametrize("encoding", ["utf-8", "utf-16"])
def test_analyze_writes_design_columns(tmp_path, encoding):
    lines = ["12:00:01.123 > " + line for line in log_lines()]        # 모니터가 시각을 붙인 기록
    log, out = write(tmp_path / "bench.log", lines, encoding), tmp_path / "out"
    assert main(["esp32", "analyze", str(log), "--output", str(out)]) == 0
    rows = table(out / "overhead_metrics.csv")
    assert len(rows) == 12 + 80 + 300
    assert {"scenario_id", "sec_mode", "conn_pattern", "node_type", "trial", "payload_bytes", "wire_bytes",
            "connect_ms", "e2e_latency_ms", "esp32_sign_us", "esp32_power_mw", "esp32_energy_mj"} <= rows[0].keys()
    assert {r["scenario_id"] for r in rows} == {"C-01", "C-02", "C-03", "C-04", "C-05"}
    assert all((r["esp32_sign_us"] == "") == (not r["sec_mode"].startswith("hmac")) for r in rows if r["sample"])
    stats = {(r["conn_pattern"], r["sec_mode"], r["metric"]): r for r in table(out / "summary.csv")}
    assert float(stats["persistent", "hmac_tls", "esp32_sign_us"]["p50"]) == 210
    assert ("persistent", "plain", "esp32_sign_us") not in stats
    assert stats["persistent", "tls", "connect_ms"]["p95"] == ""      # 3회뿐이라 꼬리는 비운다
    assert float(stats["reconnect", "plain", "connect_ms"]["p95"]) == pytest.approx(9.019)
    pairs = {(r["conn_pattern"], r["metric"], r["baseline"], r["sec_mode"]): r for r in table(out / "paired_summary.csv")}
    r = pairs["reconnect", "connect_ms", "plain", "tls"]
    assert int(r["pairs"]) == 20
    assert [float(r[k]) for k in ("median_difference", "ci95_low", "ci95_high")] == pytest.approx([891] * 3)
    assert not (out / "failures.csv").exists() and not (out / "power.csv").exists()


@pytest.mark.parametrize("edit,why", [
    (lambda s: s[:-1], "done"),                                       # 끝나기 전에 끊김
    (lambda s: s[:50] + s[51:], "줄 수"),                             # 한 줄 유실
    (lambda s: s + s, "meta"),                                        # 두 번 켠 기록
    (lambda s: [s[0], s[1].replace("plain", "none"), *s[2:]], "행을 읽을 수 없다"),
    (lambda s: [s[0].replace("meta,1", "meta,2"), *s[1:]], "행을 읽을 수 없다"),
])
def test_broken_log_is_rejected(tmp_path, edit, why):
    with pytest.raises(ValueError, match=why):
        esp32.read_log(write(tmp_path / "bench.log", edit(log_lines())))


def test_failure_lines_are_kept(tmp_path):
    lines = log_lines()
    lines.insert(-1, "BENCH,fail,reconnect,2,3,tls,connect")
    lines[-1] = lines[-1][:-1] + "1"
    records = esp32.read_log(write(tmp_path / "bench.log", lines))
    assert records["fail"] == [dict(conn_pattern="reconnect", trial=2, order=3, sec_mode="tls", reason="connect")]


def test_broken_runs_are_left_out_of_comparisons(tmp_path):
    lines = log_lines()
    lines[-1:-1] = ["BENCH,fail,reconnect,2,3,tls,connect", "BENCH,fail,power,1,3,tls,puback"]
    lines[-1] = lines[-1][:-1] + "2"
    log, out = write(tmp_path / "bench.log", lines), tmp_path / "out"
    assert main(["esp32", "analyze", str(log), "--output", str(out), "--power",
                 str(power_csv(tmp_path / "current.csv", 0)), "--voltage", "5"]) == 0
    pairs = {(r["conn_pattern"], r["metric"], r["baseline"], r["sec_mode"]): int(r["pairs"])
             for r in table(out / "paired_summary.csv")}
    assert pairs["reconnect", "connect_ms", "plain", "tls"] == 19
    assert pairs["reconnect", "connect_ms", "plain", "hmac"] == 20
    rows = {(r["sec_mode"], r["phase"]): r for r in table(out / "power.csv")}
    assert rows["tls", "paced"]["failed"] == "1" and rows["tls", "paced"]["extra_mj_per_message"] == ""
    assert rows["hmac", "paced"]["failed"] == "0" and rows["hmac", "paced"]["extra_mj_per_message"]


def power_csv(path, offset, marker=True):
    """10 ms 간격, 5 V. 대기 100 mA에 paced 동안만 모드별 전류를 더한다."""
    phases = [p for p in map(lambda s: s.split(","), log_lines()) if p[1] == "phase" and p[5] == "paced"]
    with path.open("w", encoding="utf-8", newline="") as stream:
        out = csv.writer(stream)
        out.writerow(["time_ms", "current_ma"] + ["marker"] * marker)
        for board in range(99_000, 141_000, 10):
            mode = next((p[4] for p in phases if int(p[6]) <= board < int(p[7])), None)
            out.writerow([board + offset, 100 + POWER.get(mode, 0)] + [int(mode is not None)] * marker)
    return path


@pytest.mark.parametrize("marker", [True, False])
def test_power_is_matched_to_phases(tmp_path, marker):
    log = write(tmp_path / "bench.log", log_lines())
    current = power_csv(tmp_path / "current.csv", -98_765, marker)
    args = ["esp32", "analyze", str(log), "--output", str(tmp_path / "out"), "--power", str(current), "--voltage", "5"]
    assert main(args + ([] if marker else ["--offset-ms", "-98765"])) == 0
    rows = {(r["sec_mode"], r["phase"]): r for r in table(tmp_path / "out/power.csv")}
    for mode, extra in POWER.items():
        assert float(rows[mode, "idle"]["esp32_power_mw"]) == pytest.approx(500, rel=.01)
        assert float(rows[mode, "paced"]["esp32_power_mw"]) == pytest.approx(500 + 5 * extra, rel=.01)
        # 늘어난 전력 × 6초 / 60건
        assert float(rows[mode, "paced"]["extra_mj_per_message"]) == pytest.approx(.5 * extra, rel=.05)


def test_power_problems_are_rejected(tmp_path):
    records = esp32.read_log(write(tmp_path / "bench.log", log_lines()))
    time, power, marker = esp32.read_power(power_csv(tmp_path / "a.csv", 0), 5)
    with pytest.raises(ValueError, match="올라갔는데"):
        esp32.clock_offset(time, np.zeros_like(marker), records["phase"])
    with pytest.raises(ValueError, match="모자란다"):
        list(esp32.power_rows(time[:500], power[:500], records["phase"], [], 0))
    keep = (time < 104_000) | (time > 106_000)
    with pytest.raises(ValueError, match="끊겼다"):
        list(esp32.power_rows(time[keep], power[keep], records["phase"], [], 0))
    with pytest.raises(ValueError, match="--voltage"):
        esp32.read_power(tmp_path / "a.csv", None)


@pytest.mark.parametrize("host", ["0.0.0.0", "192.168.0.10", "10.43.0.1", "broker.example.com"])
def test_broker_only_listens_inside_the_lab_network(tmp_path, host):
    with pytest.raises(SystemExit):
        main(["esp32", "broker", "--host", host, "--folder", str(tmp_path / "broker")])
    assert not (tmp_path / "broker").exists()


@pytest.mark.skipif(not (shutil.which("sh") and shutil.which("openssl") and
                         shutil.which(os.getenv("MOSQUITTO_PASSWD_BIN", "mosquitto_passwd"))),
                    reason="sh, OpenSSL, mosquitto_passwd 필요")
def test_prepare_makes_files_once(tmp_path):
    folder = tmp_path / "broker"
    esp32.prepare(folder, "10.42.0.1")
    if os.name != "nt":
        assert [(folder / n).stat().st_mode & 0o077 for n in (".", "secrets.h", "passwd")] == [0, 0, 0]
    text = (folder / "secrets.h").read_text(encoding="ascii")
    assert '#define BENCH_HOST "10.42.0.1"' in text and "BEGIN CERTIFICATE" in text and "PRIVATE KEY" not in text
    password = text.split('BENCH_PASSWORD "')[1].split('"')[0]
    assert password and password not in (folder / "passwd").read_text(encoding="ascii")
    subprocess.run(["openssl", "verify", "-CAfile", "generated/ca.crt", "-verify_ip", "10.42.0.1",
                    "generated/server.crt"], cwd=folder, check=True)
    esp32.prepare(folder, "10.42.0.1")
    assert (folder / "secrets.h").read_text(encoding="ascii") == text
    with pytest.raises(ValueError, match="다른 주소"):
        esp32.prepare(folder, "10.42.0.2")
