"""tc netem 명령 생성과 적용/복원.

명령은 리스트(argv)로만 만든다. 셸을 거치지 않으므로 인터페이스 이름이 인자로만 쓰인다.
runner를 주입하면 루트 권한 없이 dry-run으로 명령을 검사할 수 있다.
"""
from __future__ import annotations

import contextlib
import subprocess

from .safety import guard_interface
from .scenario import NetemScenario


def netem_args(s: NetemScenario) -> list[str]:
    """netem 파라미터 부분(loss/delay)을 만든다. 모두 0이면 빈 목록."""
    args: list[str] = []
    if s.loss_pct > 0:
        args += ["loss", f"{_fmt(s.loss_pct)}%"]
    if s.delay_ms > 0:
        args += ["delay", f"{_fmt(s.delay_ms)}ms"]
        if s.jitter_ms > 0:
            args += [f"{_fmt(s.jitter_ms)}ms"]
    return args


def apply_cmd(s: NetemScenario) -> list[str]:
    params = netem_args(s)
    if not params:
        params = ["delay", "0ms"]      # 무손상 대조군: netem을 걸되 영향은 없다
    return ["tc", "qdisc", "replace", "dev", s.interface, "root", "netem", *params]


def clear_cmd(interface: str) -> list[str]:
    return ["tc", "qdisc", "del", "dev", interface, "root"]


def show_cmd(interface: str) -> list[str]:
    return ["tc", "qdisc", "show", "dev", interface]


def _fmt(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else str(x)


@contextlib.contextmanager
def impairment(s: NetemScenario, *, run=subprocess.run, dry_run: bool = False):
    """시나리오를 적용하고, 블록을 벗어나면 qdisc를 원래대로(root 삭제) 되돌린다.

    dry_run이면 명령을 실행하지 않고 argv만 기록한다. 테스트와 사전 검증에 쓴다.
    yield로 넘기는 값은 실행(또는 기록)된 명령 리스트다.
    """
    guard_interface(s.interface, list(s.allow), run=run)
    log: list[list[str]] = []
    apply_argv = apply_cmd(s)
    clear_argv = clear_cmd(s.interface)
    try:
        log.append(apply_argv)
        if not dry_run:
            _run_checked(run, apply_argv)
        yield log
    finally:
        log.append(clear_argv)
        if not dry_run:
            # 복원은 실패해도 예외로 덮지 않는다. 적용된 적 없으면 "qdisc 없음"일 수 있다.
            with contextlib.suppress(subprocess.SubprocessError, OSError):
                run(clear_argv, capture_output=True, text=True)


def _run_checked(run, argv: list[str]) -> None:
    result = run(argv, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"명령 실패({result.returncode}): {' '.join(argv)}\n{result.stderr.strip()}")
