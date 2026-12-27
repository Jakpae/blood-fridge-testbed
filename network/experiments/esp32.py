"""EXP-C의 ESP32 측정(#230): 시험 전용 브로커를 띄우고, 보드가 찍은 BENCH 기록을 표로 정리한다.

보드 쪽은 firmware/bench/에 있다. 실제 게이트웨이의 계정, 키, 토픽은 쓰지 않는다.
"""
import argparse
import csv
import math
import os
import secrets
import shutil
import socket
import statistics
import subprocess
from collections import defaultdict
from itertools import combinations
from pathlib import Path

import numpy as np

from network.attacks.safety import guard_target

ROOT = Path(__file__).resolve().parents[2]
MODES = {"plain": "C-01", "hmac": "C-02", "tls": "C-03", "hmac_tls": "C-04"}
BOOTSTRAPS = 10_000
MAX_GAP_MS = 1000        # 전류 기록이 이보다 길게 비면 평균을 믿지 않는다
METRICS = {"persistent": ("connect_ms", "encode_us", "esp32_sign_us", "puback_ms"), "reconnect": ("connect_ms",)}


# ---------------------------------------------------------------- 시험 전용 브로커
def prepare(folder, host):
    """인증서, 계정, 설정, secrets.h를 만든다. 이미 있으면 그대로 쓴다 (보드를 다시 굽지 않아도 되게)."""
    if (folder / "secrets.h").exists():
        if (folder / "host").read_text(encoding="ascii") != host:
            raise ValueError(f"{folder}는 다른 주소로 만든 폴더다. 새 폴더를 지정한다")
        return
    if folder.exists() and any(folder.iterdir()):
        raise ValueError(f"{folder}가 비어 있지 않다. 새 폴더를 지정한다")
    folder.mkdir(parents=True, exist_ok=True)
    folder.chmod(0o700)      # 비밀번호와 서버 키가 들어가므로 다른 사용자가 열지 못하게 한다
    # 실제 게이트웨이와 같은 방법으로 발급해야 TLS 비용이 같다. 키는 이 폴더에 새로 만든다.
    shutil.copy(ROOT / "gateway/certs/make_certs.sh", folder)
    made = subprocess.run(["sh", "make_certs.sh", "init"], cwd=folder, env={**os.environ, "BIND_IP": host},
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    if made.returncode:
        raise ValueError(f"인증서를 만들지 못했다: {made.stderr[-500:]}")
    password = secrets.token_urlsafe(18)
    (folder / "passwd").touch(0o600)
    (folder / "passwd").write_text(f"bench:{password}\n", encoding="ascii")
    subprocess.run([os.getenv("MOSQUITTO_PASSWD_BIN", "mosquitto_passwd"), "-U", "passwd"], cwd=folder, check=True)
    (folder / "acl").write_text("user bench\ntopic write bench/v1/esp32\n", encoding="ascii")
    (folder / "mosquitto.conf").write_text(
        "per_listener_settings false\nallow_anonymous false\npassword_file passwd\nacl_file acl\n"
        f"persistence false\nlog_type error\nlog_type warning\nlistener 1883 {host}\n"
        f"listener 8883 {host}\ncertfile generated/server.crt\nkeyfile generated/server.key\n", encoding="ascii")
    ca = (folder / "generated/ca.crt").read_text(encoding="ascii").strip().replace("\n", "\\n") + "\\n"
    (folder / "host").write_text(host, encoding="ascii")
    (folder / "secrets.h").touch(0o600, exist_ok=False)           # 끝까지 만들었을 때만 생긴다
    with open(folder / "secrets.h", "w", encoding="ascii", newline="\n") as stream:
        stream.write('#pragma once\n#define BENCH_SSID ""\n#define BENCH_WIFI_PASS ""\n'
                     f'#define BENCH_HOST "{host}"\n#define BENCH_NTP "{host}"\n'
                     f'#define BENCH_PASSWORD "{password}"\n#define BENCH_CA "{ca}"\n')


def serve(folder, host):
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        raise ValueError("일반 사용자로 실행한다. root로 띄우면 Mosquitto가 권한을 낮춘 뒤 서버 키를 읽지 못한다")
    for port in (1883, 8883):      # 실제 게이트웨이의 브로커가 떠 있으면 시작하지 않는다
        with socket.socket() as sock:
            if os.name != "nt":
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((host, port))
    prepare(folder, host)
    print(f"시험 전용 브로커: {host}:1883, {host}:8883 (끝내려면 Ctrl+C)\n"
          f"{folder / 'secrets.h'}를 firmware/bench/src/secrets.h로 복사하고 Wi-Fi 이름과 비밀번호만 채운다.", flush=True)
    with subprocess.Popen([os.getenv("MOSQUITTO_BIN", "mosquitto"), "-c", "mosquitto.conf"], cwd=folder) as proc:
        try:
            return proc.wait()
        except KeyboardInterrupt:
            proc.terminate()
            return 0


# ---------------------------------------------------------------- 기록 읽기
def read_log(path):
    raw = path.read_bytes()
    # Windows PowerShell 5의 `>`는 UTF-16으로 저장한다
    text = raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8", errors="replace")
    records = defaultdict(list)
    for number, line in enumerate(text.splitlines(), 1):
        at = line.find("BENCH,")       # 모니터가 앞에 붙인 시각은 버린다
        if at < 0:
            continue
        kind, *values = line[at:].strip().split(",")[1:]
        try:
            records[kind].append(PARSERS[kind](*values))
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"{path.name} {number}행을 읽을 수 없다: {line.strip()!r}") from exc
    if len(records["meta"]) != 1:
        raise ValueError(f"BENCH,meta가 {len(records['meta'])}개다. 보드를 한 번 켜서 끝까지 돌린 기록 하나만 넣는다")
    if len(records["done"]) != 1:
        raise ValueError("BENCH,done이 없다. 측정이 끝나기 전에 기록이 끊겼다")
    got = tuple(len(records[kind]) for kind in ("conn", "msg", "phase", "fail"))
    if got != records["done"][0]:
        raise ValueError(f"줄 수가 다르다 (받은 줄 {got}, 보드가 센 줄 {records['done'][0]}). 시리얼 기록이 빠졌다")
    return records


def _mode(name):
    if name not in MODES:
        raise ValueError(name)
    return name


def _pattern(name, allowed=("persistent", "reconnect")):
    if name not in allowed:
        raise ValueError(name)
    return name


def _meta(version, fw, mhz, sdk, seed, rssi):
    if version != "1":
        raise ValueError("형식 버전")
    return dict(fw=fw, cpu_mhz=int(mhz), sdk=sdk, seed=int(seed), rssi_dbm=int(rssi))


def _conn(pattern, trial, order, mode, us, heap, low):
    return dict(conn_pattern=_pattern(pattern), trial=int(trial), order=int(order), sec_mode=_mode(mode),
                connect_ms=int(us) / 1000, free_heap=int(heap), min_free_heap=int(low))


def _msg(trial, order, mode, sample, size, encode, sign, puback):
    return dict(conn_pattern="persistent", trial=int(trial), order=int(order), sec_mode=_mode(mode),
                sample=int(sample), payload_bytes=int(size), encode_us=int(encode),
                esp32_sign_us=int(sign) if mode.startswith("hmac") else None, puback_ms=int(puback) / 1000)


def _phase(trial, order, mode, kind, start, end, messages):
    return dict(trial=int(trial), order=int(order), sec_mode=_mode(mode), phase=_pattern(kind, ("idle", "paced")),
                start_ms=int(start), end_ms=int(end), messages=int(messages))


def _fail(pattern, trial, order, mode, reason):
    return dict(conn_pattern=_pattern(pattern, ("persistent", "reconnect", "power")), trial=int(trial),
                order=int(order), sec_mode=_mode(mode), reason=reason)


PARSERS = {"meta": _meta, "conn": _conn, "msg": _msg, "phase": _phase, "fail": _fail,
           "done": lambda conn, msg, phase, fail: (int(conn), int(msg), int(phase), int(fail))}


# ---------------------------------------------------------------- 집계
def rows_of(records):
    """실험 설계 6장의 overhead_metrics 열 구성에 ESP32에서 잰 값을 더한다. 접속 행의 sample은 비워 둔다."""
    for row in sorted(records["conn"] + records["msg"],
                      key=lambda r: (r["conn_pattern"], r["trial"], r["order"], r.get("sample", 0))):
        scenario = MODES[row["sec_mode"]] if row["conn_pattern"] == "persistent" else "C-05"
        yield {**dict.fromkeys(("scenario_id", "sec_mode", "conn_pattern", "node_type", "trial", "order", "sample",
                                "payload_bytes", "wire_bytes", "connect_ms", "e2e_latency_ms", "esp32_sign_us",
                                "esp32_power_mw", "esp32_energy_mj", "encode_us", "puback_ms", "free_heap",
                                "min_free_heap")), "scenario_id": scenario, "node_type": "esp32", **row}


def summary(rows):
    for pattern, metrics in METRICS.items():
        for mode in MODES:
            for metric in metrics:
                values = sorted(r[metric] for r in rows
                                if (r["conn_pattern"], r["sec_mode"]) == (pattern, mode) and r[metric] is not None)
                if not values:
                    continue
                # 표본이 적으면 꼬리 백분위는 비운다 (EXP-C와 같은 기준)
                tail = {f"p{p}": values[math.ceil(len(values) * p / 100) - 1] if len(values) >= least else None
                        for p, least in ((95, 20), (99, 100))}
                yield dict(conn_pattern=pattern, sec_mode=mode, metric=metric, n=len(values),
                           p50=statistics.median(values), **tail, max=values[-1])


def paired(rows, failures, seed):
    """같은 회차의 중앙값끼리 뺀다. 재표집 단위는 메시지가 아니라 회차다 (EXP-C와 같은 방법).
    도중에 실패한 회차는 표본이 모자라므로 비교에서 뺀다."""
    broken = {(f["conn_pattern"], f["trial"], f["sec_mode"]) for f in failures}
    groups = defaultdict(list)
    for row in rows:
        if (row["conn_pattern"], row["trial"], row["sec_mode"]) in broken:
            continue
        for metric in METRICS[row["conn_pattern"]]:
            if row[metric] is not None:
                groups[row["conn_pattern"], metric, row["sec_mode"], row["trial"]].append(row[metric])
    medians = defaultdict(dict)
    for (pattern, metric, mode, trial), values in groups.items():
        medians[pattern, metric, mode][trial] = statistics.median(values)
    rng = np.random.default_rng(seed)
    for pattern, metrics in METRICS.items():
        for metric in metrics:
            for base, mode in combinations(MODES, 2):
                left, right = medians[pattern, metric, base], medians[pattern, metric, mode]
                diff = np.array([right[t] - left[t] for t in sorted(left.keys() & right.keys())])
                if not len(diff):
                    continue
                low = high = None
                if len(diff) > 1:
                    low, high = np.quantile(np.median(rng.choice(diff, size=(BOOTSTRAPS, len(diff))), axis=1),
                                            [.025, .975])
                yield dict(conn_pattern=pattern, metric=metric, baseline=base, sec_mode=mode, pairs=len(diff),
                           median_difference=float(np.median(diff)), ci95_low=low, ci95_high=high)


# ---------------------------------------------------------------- 전력
def read_power(path, voltage):
    """전류계 CSV: time_ms, current_ma (필수), voltage_v, marker (선택, GPIO 4를 함께 기록한 값)."""
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) < 2 or not {"time_ms", "current_ma"} <= rows[0].keys():
        raise ValueError("전류계 CSV에는 time_ms와 current_ma 열이 필요하다")
    if "voltage_v" not in rows[0] and voltage is None:
        raise ValueError("전압 열(voltage_v)이 없으면 --voltage를 지정한다")
    time = np.array([float(r["time_ms"]) for r in rows])
    volts = np.array([float(r["voltage_v"]) for r in rows]) if "voltage_v" in rows[0] else voltage
    power = np.array([float(r["current_ma"]) for r in rows]) * volts
    if not (np.isfinite(time).all() and np.isfinite(power).all() and (np.diff(time) > 0).all()):
        raise ValueError("전류계 CSV의 시각은 계속 커져야 하고 값은 유한해야 한다")
    if "marker" not in rows[0]:
        return time, power, None
    marker = np.array([float(r["marker"]) for r in rows])
    if not np.isfinite(marker).all():
        raise ValueError("marker 열에 빈 값이 있다")
    return time, power, marker >= .5


def clock_offset(time, marker, phases):
    """전류계 시각 = 보드 시각 + offset. GPIO 4가 올라간 시각과 paced 시작을 맞춘다."""
    starts = [p["start_ms"] for p in phases if p["phase"] == "paced"]
    rises = time[1:][marker[1:] & ~marker[:-1]]
    if not starts or len(rises) != len(starts):
        raise ValueError(f"GPIO 4 신호가 {len(rises)}번 올라갔는데 paced 구간은 {len(starts)}개다")
    gaps = rises - np.array(starts)
    if np.ptp(gaps) > 500:
        raise ValueError(f"구간마다 두 시계의 차이가 다르다 ({np.ptp(gaps):.0f} ms). 다른 기록인지 확인한다")
    return float(np.median(gaps))


def power_rows(time, power, phases, failures, offset):
    broken = {f["sec_mode"] for f in failures if f["conn_pattern"] == "power"}
    idle = {}
    for p in phases:
        start, end = p["start_ms"] + offset, p["end_ms"] + offset
        inside = (time >= start) & (time <= end)
        if inside.sum() < 2 or time[0] > start or time[-1] < end:
            raise ValueError(f"{p['sec_mode']} {p['phase']} 구간의 전류 기록이 없거나 모자란다")
        if np.diff(time[inside]).max() > MAX_GAP_MS:
            raise ValueError(f"{p['sec_mode']} {p['phase']} 구간의 전류 기록이 {MAX_GAP_MS} ms 넘게 끊겼다")
        mean = float(np.trapezoid(power[inside], time[inside]) / np.ptp(time[inside]))
        row = dict(scenario_id=MODES[p["sec_mode"]], sec_mode=p["sec_mode"], phase=p["phase"],
                   failed=int(p["sec_mode"] in broken), seconds=(end - start) / 1000, messages=p["messages"],
                   esp32_power_mw=mean, extra_mj_per_message=None)
        if p["phase"] == "idle":
            idle[p["sec_mode"]] = mean
        elif p["messages"] and p["sec_mode"] in idle and not row["failed"]:
            # 같은 모드에서 접속만 유지할 때보다 더 쓴 에너지를 건수로 나눈다
            row["extra_mj_per_message"] = (mean - idle[p["sec_mode"]]) * row["seconds"] / p["messages"]
        yield row


def analyze(args):
    if args.output.exists():
        raise ValueError("새 출력 폴더를 지정한다")
    if args.voltage is not None and not args.voltage > 0:
        raise ValueError("--voltage는 0보다 커야 한다")
    records = read_log(args.log)
    rows = list(rows_of(records))
    tables = {"overhead_metrics": rows, "summary": list(summary(rows)),
              "paired_summary": list(paired(rows, records["fail"], records["meta"][0]["seed"])),
              "meta": records["meta"], "failures": records["fail"]}
    if args.power:
        time, power, marker = read_power(args.power, args.voltage)
        offset = args.offset_ms
        if offset is None:
            if marker is None:
                raise ValueError("marker 열이 없으면 --offset-ms(전류계 시각 - 보드 시각)를 지정한다")
            offset = clock_offset(time, marker, records["phase"])
        tables["power"] = list(power_rows(time, power, records["phase"], records["fail"], offset))
    args.output.mkdir(parents=True)
    for name, data in tables.items():
        if data:
            with (args.output / f"{name}.csv").open("x", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=list(data[0]))
                writer.writeheader()
                writer.writerows(data)
    for r in tables["summary"]:
        print(f"{r['conn_pattern']:<10} {r['sec_mode']:<8} {r['metric']:<13} n={r['n']:<6} p50={r['p50']:.3f}")
    for r in tables.get("power", []):
        print(f"{r['sec_mode']:<8} {r['phase']:<5} {r['esp32_power_mw']:.1f} mW")
    if records["fail"]:
        print(f"주의: 실패 {len(records['fail'])}건 (failures.csv)")
    return 0


def main(argv):
    cli = argparse.ArgumentParser(prog="network.experiments esp32", description=__doc__)
    sub = cli.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("broker", help="시험 전용 브로커를 띄운다 (Linux)")
    run.add_argument("--host", default="10.42.0.1", help="이 PC의 격리망 주소 (localhost 또는 10.42.0.0/24)")
    run.add_argument("--folder", type=Path, default=ROOT / "network/experiments/results/esp32-broker",
                     help="인증서와 비밀번호를 두는 곳. git에 넣지 않는다")
    read = sub.add_parser("analyze", help="시리얼 기록을 CSV로 정리한다")
    read.add_argument("log", type=Path)
    read.add_argument("--output", type=Path, required=True)
    read.add_argument("--power", type=Path, help="전류계 CSV (time_ms, current_ma, 선택 voltage_v와 marker)")
    read.add_argument("--voltage", type=float, help="voltage_v 열이 없을 때 쓰는 공급 전압(V)")
    read.add_argument("--offset-ms", type=float, help="marker 열이 없을 때: 전류계 시각 - 보드 시각(ms)")
    args = cli.parse_args(argv)
    try:
        return serve(args.folder, guard_target(args.host)) if args.cmd == "broker" else analyze(args)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        cli.error(str(exc))
