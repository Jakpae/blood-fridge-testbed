"""EXP-C. 외부 브로커를 사용하지 않는 에뮬레이터 전송 비용 비교."""
import argparse
import csv
import hmac
import json
import math
import os
import platform
import random
import secrets
import socket
import ssl
import statistics
import subprocess
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, datetime
from itertools import combinations
from pathlib import Path
from queue import Empty, Queue
from tempfile import TemporaryDirectory
from threading import Event

import numpy as np
import paho.mqtt.client as mqtt
import psutil

from emulator.envelope import sign_body
from emulator.runner import TICKS_PER_MIN, VirtualFridge
from emulator.scenario import build_scenario
from emulator.state import BootCounter

HOST = "127.0.0.1"
MODES = {"plain": "C-01", "hmac": "C-02", "tls": "C-03", "hmac_tls": "C-04"}
COUNT, WARMUP, TRIALS, RECONNECTS = 1000, 50, 30, 50
BOOTSTRAPS = 10_000
TIMEOUT = 10


def schedule(seed):
    rng = random.Random(seed)
    for pattern, count in (("persistent", TRIALS), ("reconnect", RECONNECTS)):
        for trial in range(1, count + 1):
            modes = list(MODES)
            rng.shuffle(modes)
            for mode in modes:
                yield pattern, trial, mode


def trace(folder, seed, keys):
    # 같은 모의 측정값과 순번을 모든 모드에 사용한다. 표본 생성 시간은 측정에서 제외한다.
    ticks = (COUNT + WARMUP + 1) // 2
    data = build_scenario(math.ceil(ticks / TICKS_PER_MIN), seed)
    fridge = VirtualFridge("lab01", "fr01", data, keys, BootCounter(folder), publish_gt=False, seed=seed)
    messages = []
    for tick in range(ticks):
        for msg in fridge.tick(tick, 1_800_000_000_000 + tick * 10_000):
            messages.append((msg.topic, json.loads(msg.payload)["body"]))
    return messages[:WARMUP + COUNT]


def encode(body, key):
    if key is None:
        return body.encode()
    return json.dumps({"body": body, "tag": sign_body(key, body)}, separators=(",", ":")).encode()


def decode(payload, key):
    if key is None:
        return payload.decode()
    envelope = json.loads(payload)
    body = envelope["body"]
    if not hmac.compare_digest(envelope["tag"], sign_body(key, body)):
        raise ValueError("수신한 봉투의 서명이 일치하지 않습니다")
    return body


@contextmanager
def broker(folder):
    # 기존 브로커가 있으면 접속하지 않고 중단한다.
    for port in (1883, 8883):
        with socket.socket() as sock:
            # 이전 회차의 TIME_WAIT만 허용한다. Windows는 사용 중인 포트도 공유할 수 있어 제외한다.
            if os.name != "nt":
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((HOST, port))
    subprocess.run([os.getenv("OPENSSL_BIN", "openssl"), "req", "-x509", "-newkey", "rsa:2048",
                    "-nodes", "-days", "1", "-subj", "/CN=localhost",
                    "-addext", f"subjectAltName=IP:{HOST}", "-keyout", "server.key",
                    "-out", "server.crt"], cwd=folder, check=True, stderr=subprocess.PIPE)
    (folder / "mosquitto.conf").write_text(
        f"allow_anonymous true\nset_tcp_nodelay true\nlistener 1883 {HOST}\nlistener 8883 {HOST}\n"
        "certfile server.crt\nkeyfile server.key\nlog_type error\n", encoding="ascii")
    with subprocess.Popen([os.getenv("MOSQUITTO_BIN", "mosquitto"), "-c", "mosquitto.conf"],
                          cwd=folder) as proc:
        try:
            deadline = time.monotonic() + TIMEOUT
            while proc.poll() is None:
                try:
                    with socket.create_connection((HOST, 1883), timeout=1):
                        break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError("임시 브로커 준비 시간 초과")
                    time.sleep(.05)
            if proc.poll() is not None:
                raise RuntimeError("임시 브로커 실행 실패")
            yield folder / "server.crt"
            if proc.poll() is not None:
                raise RuntimeError("측정 도중 브로커 종료")
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()


def pump(client, ready):
    deadline = time.monotonic() + TIMEOUT
    while not ready:
        if client.loop(timeout=1) != mqtt.MQTT_ERR_SUCCESS or time.monotonic() > deadline:
            raise RuntimeError("MQTT 응답 실패 또는 시간 초과")
    if ready[0].is_failure:
        raise RuntimeError(f"MQTT 요청 거부 ({ready[0]})")


@contextmanager
def connection(mode, cert):
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, reconnect_on_failure=False)
    tls = mode.endswith("tls")
    if tls:
        client.tls_set_context(ssl.create_default_context(cafile=str(cert)))
    ready = []
    client.on_connect = lambda c, u, flags, reason, props: ready.append(reason)
    start = time.perf_counter_ns()
    try:
        client.connect(HOST, 8883 if tls else 1883)
        pump(client, ready)
        yield client, (time.perf_counter_ns() - start) / 1e6
    finally:
        client.disconnect()


def key_for(topic, keys, mode):
    return keys[topic.removeprefix("bft/v1/").removesuffix("/tele")] if mode.startswith("hmac") else None


@contextmanager
def subscriber(mode, cert, keys):
    received = Queue()
    ready = []

    def receive(client, userdata, msg):
        try:
            body = decode(msg.payload, key_for(msg.topic, keys, mode))
            received.put((time.perf_counter_ns(), msg.topic, body, msg.qos))
        except (ValueError, KeyError, TypeError) as exc:
            received.put(exc)

    with connection(mode, cert) as (client, _):
        client.on_message = receive
        client.on_subscribe = lambda c, u, mid, codes, props: ready.extend(codes)
        client.subscribe("bft/v1/lab01/fr01/+/tele", qos=1)
        pump(client, ready)
        if ready[0].value != 1:
            raise RuntimeError("QoS 1 구독 실패")
        client.loop_start()
        try:
            yield received
        finally:
            client.disconnect()
            client.loop_stop()


def measure(cert, keys, messages, seed):
    for order, (pattern, trial, mode) in enumerate(schedule(seed), 1):
        persistent = pattern == "persistent"
        base = dict(scenario_id=MODES[mode] if persistent else "C-05", sec_mode=mode,
                    conn_pattern=pattern, node_type=None, trial=trial, payload_bytes=None,
                    wire_bytes=None, connect_ms=None, e2e_latency_ms=None, esp32_sign_us=None,
                    esp32_power_mw=None, esp32_energy_mj=None, order=order, seed=seed, sample=None)
        if not persistent:
            with connection(mode, cert) as (_, elapsed):
                yield dict(base, connect_ms=elapsed)
            continue
        with subscriber(mode, cert, keys) as received, connection(mode, cert) as (pub, elapsed):
            pub.loop_start()
            try:
                for i, (topic, body) in enumerate(messages, 1 - WARMUP):
                    key = key_for(topic, keys, mode)
                    start = time.perf_counter_ns()
                    payload = encode(body, key)
                    info = pub.publish(topic, payload, qos=1)
                    info.wait_for_publish(timeout=TIMEOUT)
                    if not info.is_published():
                        raise TimeoutError("PUBACK 시간 초과")
                    item = received.get(timeout=TIMEOUT)
                    if isinstance(item, Exception):
                        raise item
                    end, actual_topic, actual_body, qos = item
                    if (actual_topic, actual_body, qos) != (topic, body, 1):
                        raise ValueError("수신 토픽·본문·QoS 불일치")
                    if i > 0:
                        yield dict(base, node_type=topic.split("/")[-2], sample=i,
                                   payload_bytes=len(payload), connect_ms=elapsed if i == 1 else None,
                                   e2e_latency_ms=(end - start) / 1e6)
            finally:
                pub.disconnect()
                pub.loop_stop()


def cpu_name():
    if platform.system() == "Darwin":
        return subprocess.check_output(["/usr/sbin/sysctl", "-n", "machdep.cpu.brand_string"],
                                       text=True).strip()
    if platform.system() == "Linux":
        with Path("/proc/cpuinfo").open(encoding="utf8") as stream:
            for line in stream:
                key, _, value = line.partition(":")
                if key.strip() in ("model name", "Hardware", "Model"):
                    return value.strip()
    if platform.system() == "Windows":
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            return winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
    return platform.processor() or "unknown"


def monitor_cpu(ready, stop):
    # 첫 호출은 기준점만 잡는다. 마지막 1초 미만 구간도 측정 시간과 함께 보존한다.
    rows = []
    psutil.cpu_percent()
    previous = time.perf_counter()
    ready.set()
    while True:
        done = stop.wait(1)
        percent = psutil.cpu_percent()
        now = time.perf_counter()
        rows.append(dict(end_utc=datetime.now(UTC).isoformat(), interval_s=now - previous,
                         cpu_percent=percent))
        if done:
            return rows
        previous = now


def measured_run(cert, keys, messages, seed):
    ready, stop = Event(), Event()
    with ThreadPoolExecutor(max_workers=1) as pool:
        monitor = pool.submit(monitor_cpu, ready, stop)
        try:
            if not ready.wait(TIMEOUT):
                raise TimeoutError("CPU 부하 측정 시작 실패")
            rows = list(measure(cert, keys, messages, seed))
        finally:
            stop.set()
        return rows, monitor.result()


def trial_summary(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row["conn_pattern"], row["trial"], row["sec_mode"]].append(row)
    for group in groups.values():
        out = {k: group[0][k] for k in ("scenario_id", "conn_pattern", "trial", "sec_mode", "order", "seed")}
        out["samples"] = len(group)
        for field in ("payload_bytes", "e2e_latency_ms", "connect_ms"):
            values = [r[field] for r in group if r[field] is not None]
            out[field + "_median"] = statistics.median(values) if values else None
        yield out


def paired_summary(trials, seed):
    # 같은 회차의 중앙값끼리 먼저 뺀다. 재표집 단위는 메시지가 아니라 회차다.
    groups = defaultdict(dict)
    for row in trials:
        groups[row["conn_pattern"], row["sec_mode"]][row["trial"]] = row
    rng = np.random.default_rng(seed)
    for pattern in ("persistent", "reconnect"):
        for base, mode in combinations(MODES, 2):
            left, right = groups[pattern, base], groups[pattern, mode]
            for metric in ("e2e_latency_ms", "connect_ms"):
                field = metric + "_median"
                differences = np.array([right[t][field] - left[t][field] for t in sorted(left.keys() & right.keys())
                                        if right[t][field] is not None and left[t][field] is not None])
                n = len(differences)
                if not n:
                    continue
                low = high = None
                if n > 1:
                    samples = rng.choice(differences, size=(BOOTSTRAPS, n))
                    low, high = np.quantile(np.median(samples, axis=1), [.025, .975])
                yield dict(conn_pattern=pattern, metric=metric, baseline=base, sec_mode=mode,
                           pairs=n, median_difference_ms=float(np.median(differences)),
                           ci95_low_ms=low, ci95_high_ms=high, seed=seed, resamples=BOOTSTRAPS if n > 1 else 0)


def summary(rows):
    for pattern in ("persistent", "reconnect"):
        for mode in MODES:
            group = [r for r in rows if r["conn_pattern"] == pattern and r["sec_mode"] == mode]
            out = {k: group[0][k] for k in ("scenario_id", "sec_mode", "conn_pattern")}
            sizes = [r["payload_bytes"] for r in group if r["payload_bytes"] is not None]
            out.update(samples=len(group), payload_bytes=statistics.mean(sizes) if sizes else None)
            for field in ("e2e_latency_ms", "connect_ms"):
                values = sorted(r[field] for r in group if r[field] is not None)
                out[field + "_n"] = len(values)
                out[field + "_max"] = values[-1] if values else None
                out[field + "_p50"] = statistics.median(values) if values else None
                for p, minimum in ((95, 20), (99, 100)):
                    out[f"{field}_p{p}"] = (values[math.ceil(len(values) * p / 100) - 1]
                                           if len(values) >= minimum else None)
            yield out


def main(argv):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, required=True)
    cli.add_argument("--seed", type=int, default=2026)
    args = cli.parse_args(argv)
    if args.output.exists() or args.seed < 0:
        cli.error("새 출력 폴더와 음수가 아닌 시드를 지정하세요")
    try:
        with TemporaryDirectory(prefix="bft-expc-") as tmp:
            folder = Path(tmp)
            keys = {f"lab01/fr01/{n}": secrets.token_bytes(32) for n in ("pwr", "env")}
            messages = trace(folder, args.seed, keys)
            machine = dict(cpu_name=cpu_name(), architecture=platform.machine(), seed=args.seed)
            with broker(folder) as cert:
                rows, usage = measured_run(cert, keys, messages, args.seed)
        machine["cpu_mean_percent"] = statistics.fmean(
            [r["cpu_percent"] for r in usage], weights=[r["interval_s"] for r in usage])
        trials = list(trial_summary(rows))
        pairs = list(paired_summary(trials, args.seed))
        summaries = [dict(row, **machine) for row in summary(rows)]
        args.output.mkdir(parents=True, exist_ok=False)
        for name, data in (("overhead_metrics", rows), ("summary", summaries), ("cpu", usage),
                           ("trial_summary", trials), ("paired_summary", pairs)):
            with (args.output / f"{name}.csv").open("x", encoding="utf8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=list(data[0]))
                writer.writeheader()
                writer.writerows(data)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError, Empty) as exc:
        cli.error(str(exc) or "MQTT 수신 시간 초과")
    return 0
