"""격리망 테스트베드에 공격 봉투를 주입해 게이트웨이 수집기의 차단을 검증한다.

    python -m network.attacks --host localhost --site lab01 --fridge fr01
    python -m network.attacks --tls --cafile gateway/certs/generated/ca.crt   # 8883 전용 게이트웨이

대상은 safety.guard_target으로 localhost와 10.42.0.0/24로만 제한한다. 공격을 발행한 뒤,
게이트웨이가 기록한 verdict는 `python -m network verdict <gateway.db>`로 확인한다(network/README.md).
"""
from __future__ import annotations

import argparse
import sys
import time

import paho.mqtt.client as mqtt

from .craft import clock_skew_attacks, injection_attacks, replay_attacks
from .safety import guard_target

PREFIX = "bft/v1"


def capture(client: mqtt.Client, site: str, fridge: str, seconds: float) -> dict[str, bytes]:
    """재전송 공격용으로 정상 tele 한 건씩을 가로챈다 (선에서 들을 수 있다고 가정)."""
    grabbed: dict[str, bytes] = {}
    nodes = {f"{PREFIX}/{site}/{fridge}/{n}/tele": f"{site}/{fridge}/{n}" for n in ("pwr", "env")}

    def on_message(cl, userdata, msg):
        nid = nodes.get(msg.topic)
        if nid and nid not in grabbed:
            grabbed[nid] = msg.payload

    client.on_message = on_message
    for t in nodes:
        client.subscribe(t, qos=1)
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline and len(grabbed) < len(nodes):
        client.loop(timeout=0.2)
    for t in nodes:
        client.unsubscribe(t)
    client.on_message = None
    return grabbed


def account_client_id(site: str, username: str) -> str:
    """게이트웨이가 계정마다 정한 client ID (#135, gateway/README.md의 표). 다른 ID로는 접속이 거부된다."""
    fixed = {"collector": "gateway", "dashboard": "bft-dashboard-bridge", "eval": "eval"}
    if username in fixed:
        return fixed[username]
    fridge, _, node = username.rpartition("-")
    if node == "det":
        return f"det-{site}-{fridge}"
    return f"{'emu-' if node == 'gt' else ''}{site}-{username}"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m network.attacks", description=__doc__)
    p.add_argument("--host", default="localhost", help="localhost 또는 10.42.0.0/24 주소만 허용")
    p.add_argument("--port", type=int, help="기본 1883, --tls면 8883")
    p.add_argument("--tls", action="store_true", help="TLS로 접속 (--cafile 필요, 인증서 검증은 끌 수 없다)")
    p.add_argument("--cafile", help="브로커 인증서를 검증할 CA (예: gateway/certs/generated/ca.crt)")
    p.add_argument("--site", default="lab01")
    p.add_argument("--fridge", default="fr01")
    p.add_argument("--capture-seconds", type=float, default=0.0,
                   help="재전송 공격용으로 정상 표본을 가로채는 시간. 0이면 주입 공격만 보낸다")
    p.add_argument("--username", help="브로커 계정 (비밀번호는 환경변수 BFT_ATTACK_PASSWORD)")
    p.add_argument("--client-id", help="MQTT client ID. 기본은 --username 계정에 정해진 ID. "
                                       "같은 계정을 쓰는 노드가 접속 중이면 그 연결이 끊긴다")
    p.add_argument("--clock-skew", action="store_true",
                   help="시계가 틀어진 정상 노드(NTP 위조 등)를 모사한다 (future_ts, past_stale). --keys-file 필요")
    p.add_argument("--keys-file", help="시험 환경의 노드 키 파일 (python -m emulator keygen). --clock-skew에서만 쓴다")
    p.add_argument("--dry-run", action="store_true", help="연결·발행 없이 보낼 공격 목록만 출력한다")
    args = p.parse_args(argv)

    address = guard_target(args.host)      # 외부 대상이면 여기서 거부
    if args.tls != bool(args.cafile):
        raise SystemExit("--tls와 --cafile은 함께 지정하세요")
    port = args.port if args.port is not None else (8883 if args.tls else 1883)
    if not 1 <= port <= 65535:
        raise SystemExit("포트 범위를 확인하세요")

    now_ms = time.time_ns() // 1_000_000
    attacks = injection_attacks(args.site, args.fridge, now_ms)
    if args.clock_skew:
        if not args.keys_file:
            raise SystemExit("--clock-skew에는 --keys-file(시험 환경 노드 키)이 필요합니다")
        from emulator.keys import KeyStore
        ks = KeyStore(args.keys_file)
        for n in ("pwr", "env"):
            nid = f"{args.site}/{args.fridge}/{n}"
            attacks += clock_skew_attacks(nid, ks.get(nid), now_ms)

    if args.dry_run:
        for a in attacks:
            print(f"{a.name:16s} → {a.expected:12s} {a.topic}  ({a.note})")
        print(f"[dry-run] 대상 {address}:{port}{' (TLS)' if args.tls else ''}, 주입 공격 {len(attacks)}건", file=sys.stderr)
        return 0

    import os
    client_id = args.client_id or (account_client_id(args.site, args.username) if args.username else "")
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id, reconnect_on_failure=False)
    if args.username:
        password = os.environ.get("BFT_ATTACK_PASSWORD")
        if not password:
            raise SystemExit("BFT_ATTACK_PASSWORD가 필요합니다")
        client.username_pw_set(args.username, password)
    if args.tls:
        client.tls_set(ca_certs=args.cafile)      # 인증서와 주소(SAN)를 모두 검증한다
    client.connect(address, port)
    client.loop_start()
    try:
        if args.capture_seconds > 0:
            client.loop_stop()
            grabbed = capture(client, args.site, args.fridge, args.capture_seconds)
            client.loop_start()
            # 방금 가로챈 표본은 게이트웨이도 이미 받았으므로 stale이 아니라 replay로 막힌다.
            # 그래서 stale_replay는 여기서 보내지 않는다. 신선도 거부는 --clock-skew(past_stale)로 시험한다.
            attacks += replay_attacks(grabbed, now_ms)
        for a in attacks:
            info = client.publish(a.topic, a.payload, qos=1)
            info.wait_for_publish(5)
            if not info.is_published():
                raise SystemExit(f"브로커가 {a.name}의 수신을 확인하지 않았습니다. 계정, client ID, 포트를 확인하세요")
            print(f"보냄 {a.name:16s} → 기대 {a.expected:12s} {a.topic}")
    finally:
        client.loop_stop()
        client.disconnect()
    print(f"공격 {len(attacks)}건 발행. 게이트웨이 verdict는 `python -m network verdict <db>`로 확인한다.",
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
