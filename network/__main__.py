"""테스트베드의 MQTT 구독 성능과 저장된 판정을 CSV로 출력한다."""
import argparse
import csv
import ipaddress
import os
import sqlite3
import sys
import time
from pathlib import Path

import paho.mqtt.client as mqtt

from gateway.collector.topology import client_id

from .metrics import Observations, topics, verdicts


def target(host):
    if host == "localhost":
        return "127.0.0.1"
    if host == "::1":
        return host
    ip = ipaddress.IPv4Address(host)
    if host != "127.0.0.1" and ip not in ipaddress.IPv4Network("10.42.0.0/24"):
        raise ValueError("격리망 외부 주소는 허용하지 않습니다")
    return str(ip)


def measure(args, selected):
    if args.username == "collector":
        raise ValueError("collector는 수집기 전용 계정입니다. 대기 표본 보호를 위해 observe에서 사용할 수 없습니다")
    address = target(args.host)
    port = args.port if args.port is not None else (8883 if args.cafile else 1883)
    if not 1 <= port <= 65535:
        raise ValueError("포트 범위를 확인하세요")
    identity = client_id(args.site, args.username) if args.username else ""
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=identity,
                         clean_session=True, reconnect_on_failure=False)
    if args.cafile:
        client.tls_set(ca_certs=args.cafile)
    if args.username:
        password = os.environ.get("BFT_OBSERVER_PASSWORD")
        if not password:
            raise ValueError("BFT_OBSERVER_PASSWORD가 필요합니다")
        client.username_pw_set(args.username, password)

    data = {t: Observations() for t in selected}
    connected_ms = ready = None
    received = 0

    def connected(c, userdata, flags, reason, props):
        nonlocal connected_ms
        if reason.is_failure:
            raise ConnectionError(f"MQTT 연결 거절 {reason}")
        connected_ms = (time.perf_counter_ns() - begin) / 1e6
        if c.subscribe([(t, 1) for t in selected])[0] != mqtt.MQTT_ERR_SUCCESS:
            raise ConnectionError("구독 요청 실패")

    def subscribed(c, userdata, mid, reasons, props):
        nonlocal ready
        if len(reasons) != len(selected) or any(r.is_failure for r in reasons):
            raise ConnectionError("구독 거절")
        ready = time.monotonic()
        print("구독 준비 완료", file=sys.stderr, flush=True)

    def message(c, userdata, msg):
        nonlocal received
        if not msg.retain and msg.topic in data:
            now = time.time_ns() // 1_000_000 if args.clock == "wall" else None
            data[msg.topic].add(msg.topic, msg.payload, now)
            received += 1

    client.on_connect = connected
    client.on_subscribe = subscribed
    client.on_message = message
    begin = time.perf_counter_ns()
    client.connect(address, port)
    try:
        deadline = time.monotonic() + 10
        while True:
            if ready is None:
                if time.monotonic() >= deadline:
                    raise TimeoutError("MQTT 연결 또는 구독 응답 시간 초과")
            elif time.monotonic() - ready >= args.seconds or received >= args.limit:
                break
            if client.loop(timeout=.1) != mqtt.MQTT_ERR_SUCCESS:
                raise ConnectionError("MQTT 연결 끊김")
    finally:
        client.disconnect()
    mode = "hmac_tls" if args.cafile else "hmac"
    return [dict(topic=t, clock=args.clock, sec_mode=mode, connect_ms=connected_ms,
                 stopped_by="limit" if received >= args.limit else "seconds",
                 **obs.summary()) for t, obs in data.items()]


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    live = commands.add_parser("observe", help="MQTT 구독 계측")
    live.add_argument("--host", default="localhost")
    live.add_argument("--port", type=int)
    live.add_argument("--cafile", type=Path, help="TLS 검증용 CA 인증서")
    live.add_argument("--username", help="관측용 MQTT 계정 (수집기 전용 collector 제외)")
    live.add_argument("--seconds", type=int, default=60)
    live.add_argument("--limit", type=int, default=100000)
    log = commands.add_parser("verdict", help="게이트웨이 판정 집계")
    log.add_argument("db", type=Path)
    log.add_argument("--start-ms", type=int, default=0)
    log.add_argument("--stop-ms", type=int, default=2**63 - 1)
    for cmd in (live, log):
        cmd.add_argument("--site", default="lab01")
        cmd.add_argument("--fridge", default="fr01")
        cmd.add_argument("--clock", choices=["wall", "message"], required=True)
    args = cli.parse_args(argv)
    try:
        selected = topics(args.site, args.fridge)
        if args.command == "observe":
            if args.seconds <= 0 or args.limit <= 0:
                raise ValueError("시간과 수신 상한은 양수여야 합니다")
            rows = measure(args, selected)
        else:
            rows = verdicts(args.db, selected, args.start_ms, args.stop_ms, args.clock)
    except (ValueError, OSError, OverflowError, sqlite3.Error) as exc:
        cli.error(str(exc))
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    main()
