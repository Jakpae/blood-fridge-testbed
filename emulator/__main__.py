"""python -m emulator [run 옵션] | python -m emulator keygen ..."""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta, timezone

from ._simlib import ATTACKS, DAY, FRIDGES
from .envelope import node_id
from .keys import KeyStore, keygen_lines
from .runner import NODES, Clock, VirtualFridge, run
from .scenario import AttackSpec, build_scenario
from .state import DEFAULT_STATE_DIR, BootCounter


def fridge_names(n: int) -> list[str]:
    return [f"fr{i + 1:02d}" for i in range(n)]


def parse_start(s: str | None, now: datetime | None = None, lead_s: float = 5.0) -> datetime:
    """--start가 없으면 lead_s초 이상 남은 다음 정각 분 (실시간 재생에서 ts가 벽시계와 맞도록)."""
    if s is None:
        now = (now or datetime.now().astimezone()) + timedelta(seconds=lead_s)
        return now.replace(second=0, microsecond=0) + timedelta(minutes=1)
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.astimezone()  # 로컬 시간대로 해석
    if dt.second or dt.microsecond:
        raise SystemExit("--start는 분 단위로 맞춰야 한다 (초는 0)")
    return dt


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m emulator", description="가상 혈액 냉장고 노드 (docs/interfaces.md v1)")
    g = p.add_argument_group("출력")
    g.add_argument("--broker", default="localhost", help="MQTT 브로커 주소 (기본 localhost)")
    g.add_argument("--port", type=int, help="기본 1883, --tls면 8883")
    g.add_argument("--tls", action="store_true", help="TLS로 접속")
    g.add_argument("--cafile", help="TLS CA 인증서")
    g.add_argument("--auth-file", help="MQTT 계정 .env 파일 (게이트웨이 .env를 그대로 쓴다: MQTT_FR01_PWR 또는 MQTT_PWR)")
    g.add_argument("--stdout", action="store_true", help="브로커 대신 표준출력으로 JSON Lines 출력")
    g = p.add_argument_group("시나리오")
    g.add_argument("--site", default="lab01")
    g.add_argument("--fridges", type=int, default=1, help="동시에 돌릴 냉장고 수 (fr01, fr02, ...)")
    g.add_argument("--seed", type=int, default=2026)
    g.add_argument("--duration-min", type=int, default=2 * DAY, help="시나리오 길이 [분] (기본 2일)")
    g.add_argument("--start", help="시뮬레이션 시작 시각 ISO 형식, 초는 0 (기본: 5초 이상 남은 다음 정각 분)")
    g.add_argument("--speed", type=float, default=1.0, help="재생 배율. 1=실시간, 60=1초에 1분, 0=최대 속도")
    g.add_argument("--attack", choices=list(ATTACKS), help="주입할 공격 (simulation/attacks.py)")
    g.add_argument("--at", type=int, help="공격 시작 [분, 시나리오 처음부터]")
    g.add_argument("--attack-len", type=int, help="공격 길이 [분] (기본: 끝까지, missing은 60분)")
    g.add_argument("--attack-fridge", default="fr01", help="공격할 냉장고 (기본 fr01)")
    g.add_argument("--no-gt", action="store_true", help="정답 데이터(gt/tele)를 발행하지 않는다")
    g.add_argument("--intra", choices=["hold", "interp"], default="hold",
                   help="한 분 안의 10초 표본: hold=분 값 그대로(기본), interp=이웃 분 사이 보간 (분 평균 유지, 손실 실험용)")
    g.add_argument("--noise", type=float, default=0.0,
                   help="--intra interp에서 10초 표본 센서 잡음 배율 (1이면 T 0.05°C, P 0.5 kPa, W 2 W, Ta 0.05°C)")
    g = p.add_argument_group("키와 상태")
    g.add_argument("--keys-file", help="HMAC 키 .env 파일 (없으면 환경변수 BFT_KEY_*)")
    g.add_argument("--state-dir", default=str(DEFAULT_STATE_DIR), help="부팅 카운터 저장 위치")
    return p


def keygen_main(argv):
    p = argparse.ArgumentParser(prog="python -m emulator keygen", description="노드별 HMAC 키를 .env 형식으로 만든다")
    p.add_argument("--site", default="lab01")
    p.add_argument("--fridges", type=int, default=1)
    p.add_argument("--with-det", action="store_true", help="탐지기(det) 키도 만든다")
    p.add_argument("--out", help="저장할 파일 (기본: 표준출력). 이미 있으면 덮어쓰지 않는다")
    a = p.parse_args(argv)
    nodes = list(NODES) + (["det"] if a.with_det else [])
    ids = [node_id(a.site, f, n) for f in fridge_names(a.fridges) for n in nodes]
    text = "# 생성: python -m emulator keygen. 이 파일은 커밋하지 않는다.\n" + "\n".join(keygen_lines(ids)) + "\n"
    if a.out:
        from pathlib import Path
        out = Path(a.out)
        if out.exists():
            raise SystemExit(f"{out}이 이미 있다. 덮어쓰지 않는다.")
        out.write_text(text, encoding="utf-8")
        print(f"{len(ids)}개 키를 {out}에 저장했다", file=sys.stderr)
    else:
        sys.stdout.write(text)


def run_main(argv):
    a = build_parser().parse_args(argv)
    if a.speed < 0:
        raise SystemExit("--speed는 0 이상이어야 한다")
    if float(a.speed).is_integer():
        a.speed = int(a.speed)   # status.speed를 1, 60처럼 정수로 보낸다
    if (a.attack is None) != (a.at is None):
        raise SystemExit("--attack과 --at은 함께 지정해야 한다")
    start = parse_start(a.start)
    t0_ms = int(start.astimezone(timezone.utc).timestamp() * 1000)
    local_start_min = start.hour * 60 + start.minute   # 외기 온도·문 열림의 하루 주기용

    keys = KeyStore(a.keys_file)
    boots = BootCounter(a.state_dir)
    fridges = []
    for i, name in enumerate(fridge_names(a.fridges)):
        attack = None
        if a.attack and name == a.attack_fridge:
            attack = AttackSpec(a.attack, a.at, a.attack_len)
        df = build_scenario(a.duration_min, seed=a.seed + 1000 * i, plant=FRIDGES[i % len(FRIDGES)],
                            start_min=local_start_min, attack=attack)
        fridges.append(VirtualFridge(a.site, name, df, keys, boots, publish_gt=not a.no_gt, seed=a.seed + i,
                                     intra=a.intra, noise=a.noise))

    if a.stdout:
        from .publishers import StdoutPublisher
        pub = StdoutPublisher()
    else:
        from .publishers import MqttPublisher
        port = a.port or (8883 if a.tls else 1883)
        pub = MqttPublisher(fridges, a.broker, port, tls=a.tls, cafile=a.cafile, auth_file=a.auth_file)
        print(f"[emulator] {a.broker}:{port} 접속, 냉장고 {len(fridges)}대, 배율 {a.speed}", file=sys.stderr)
    try:
        live = a.start is None and a.speed == 1
        clock = Clock(t0_ms, a.speed, wall=live)
        if live:
            print(f"[emulator] 실시간 재생: {start.isoformat(timespec='seconds')}부터 벽시계에 맞춰 보낸다", file=sys.stderr)
        n = run(fridges, pub, t0_ms, a.speed, clock=clock)
        if clock.skipped:
            print(f"[emulator] 이미 지난 표본 {clock.skipped}틱은 건너뛰었다", file=sys.stderr)
    except KeyboardInterrupt:
        print("[emulator] 중단", file=sys.stderr)
        return
    print(f"[emulator] 끝, 메시지 {n}개", file=sys.stderr)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "keygen":
        keygen_main(argv[1:])
    else:
        run_main(argv[1:] if argv and argv[0] == "run" else argv)


if __name__ == "__main__":
    main()
