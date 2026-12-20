"""격리망 인터페이스에 손상 시나리오를 적용한다.

    python -m network.impair network/impair/scenarios/loss_05.yaml --interface bft0 --duration 60
    python -m network.impair network/impair/scenarios/loss_05.yaml --dry-run

--dry-run은 루트 권한 없이 tc 명령을 검사한다(적용하지 않는다). --interface와 --allow로 시나리오 값을
덮어쓸 수 있다. duration 동안 적용했다가 자동으로 원래 qdisc로 되돌린다. Ctrl+C로도 되돌린다.
tc는 Linux 전용이며 적용에는 root(또는 CAP_NET_ADMIN)가 필요하다.
"""
from __future__ import annotations

import argparse
import dataclasses
import sys
import time

from .netem import impairment, show_cmd
from .scenario import NetemScenario


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m network.impair", description=__doc__)
    p.add_argument("scenario", help="YAML 시나리오 경로")
    p.add_argument("--interface", help="시나리오의 interface를 덮어쓴다")
    p.add_argument("--allow", action="append", help="허용 인터페이스 추가 (여러 번 가능)")
    p.add_argument("--duration", type=float, default=0.0, help="적용 유지 시간(초). 0이면 바로 되돌린다")
    p.add_argument("--dry-run", action="store_true", help="tc를 실행하지 않고 명령만 출력한다")
    args = p.parse_args(argv)

    s = NetemScenario.load(args.scenario)
    changes = {}
    if args.interface:
        changes["interface"] = args.interface
    if args.allow:
        changes["allow"] = tuple(dict.fromkeys((*s.allow, *args.allow)))
    if changes:
        s = dataclasses.replace(s, **changes)

    try:
        with impairment(s, dry_run=args.dry_run) as log:
            for argv_cmd in log[:1]:
                tag = "[dry-run] " if args.dry_run else ""
                print(tag + " ".join(argv_cmd))
            if args.dry_run:
                print("[dry-run] 되돌리기: " + " ".join(["tc", "qdisc", "del", "dev", s.interface, "root"]))
                print("[dry-run] 확인:     " + " ".join(show_cmd(s.interface)))
                return 0
            print(f"적용함: {s.interface} loss={s.loss_pct}% delay={s.delay_ms}ms jitter={s.jitter_ms}ms",
                  file=sys.stderr)
            if args.duration > 0:
                time.sleep(args.duration)
    except (ValueError, RuntimeError) as exc:
        print(f"오류: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("중단됨. qdisc를 되돌렸다.", file=sys.stderr)
    if not args.dry_run:
        print("되돌림 완료.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
