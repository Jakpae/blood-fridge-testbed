"""python -m detection {run | calibrate | replay | export | evaluate} ..."""
from __future__ import annotations

import argparse
import sys

from .binning import GRACE_MS
from .engine import ENV_LOST_MIN, POWER_LOST_MIN
from .service import RESUME_MAX_GAP_MIN, STATE_DIR


def build_parser():
    p = argparse.ArgumentParser(prog="python -m detection", description="실시간 위변조 탐지 엔진 (docs/interfaces.md v1)")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="MQTT로 구독해서 실시간 탐지")
    r.add_argument("--artifact", required=True, help="calibrate로 만든 .joblib")
    r.add_argument("--site", default="lab01")
    r.add_argument("--fridge", default="fr01")
    r.add_argument("--broker", default="localhost")
    r.add_argument("--port", type=int)
    r.add_argument("--tls", action="store_true")
    r.add_argument("--cafile")
    r.add_argument("--keys-file", help="BFT_KEY_* .env (pwr, env 검증용과 det 서명용)")
    r.add_argument("--auth-file", help="MQTT 계정 .env (MQTT_FR01_DET 또는 MQTT_DET)")
    r.add_argument("--clock", choices=["wall", "message"], default="wall",
                   help="wall: 벽시계로 구간을 닫고 신선도 검사. message: 메시지 ts로 닫고 신선도 검사 생략 (에뮬레이터 가속용)")
    r.add_argument("--grace-ms", type=int, default=GRACE_MS,
                   help="표본이 덜 온 1분 구간을 닫기 전에 기다리는 최대 시간. 두 노드의 표본이 다 왔으면 바로 닫는다")
    r.add_argument("--stall-s", type=float, default=10.0,
                   help="message 시계: 한 노드의 메시지가 이만큼(초) 안 오면 멈춘 것으로 보고 기다리지 않는다")
    r.add_argument("--stall-ms", type=int, default=1_800_000,
                   help="message 시계: 노드 간 메시지 시각 차이가 이만큼 벌어지면 무조건 구간을 닫는다 (메모리 상한)")
    r.add_argument("--idle-close-s", type=float, default=30.0,
                   help="message 시계: 메시지가 이만큼(초) 끊기면 남은 구간을 닫는다")
    r.add_argument("--state-dir", default=str(STATE_DIR),
                   help="재전송 방지 카운터(last_*.json)와 엔진 상태(engine_*.json)를 저장하는 곳")
    r.add_argument("--no-resume", action="store_true",
                   help="저장한 엔진 상태를 쓰지 않고 예열 30분부터 다시 시작한다")
    r.add_argument("--resume-max-gap-min", type=int, default=RESUME_MAX_GAP_MIN,
                   help="재시작 공백(분)이 이보다 길면 저장한 엔진 상태를 버리고 예열부터 다시 한다")
    r.add_argument("--state-every-min", type=int, default=1, help="엔진 상태를 이 분마다 저장한다 (종료할 때도 저장)")
    r.add_argument("--power-lost-min", type=int, default=POWER_LOST_MIN,
                   help="전력값(W)이 이 분 수만큼 연속으로 없으면 det/alarm으로 power_lost 경보를 보낸다")
    r.add_argument("--env-lost-min", type=int, default=ENV_LOST_MIN,
                   help="표시 온도(T)가 이 분 수만큼 연속으로 없으면 det/alarm으로 env_lost 경보를 보낸다")
    r.add_argument("--max-minutes", type=int, help="이 분 수를 처리하면 끝낸다 (테스트용)")

    c = sub.add_parser("calibrate", help="정상 운전 데이터로 아티팩트 학습")
    c.add_argument("--sim", type=int, metavar="N", help="simulation 냉장고 N번(0~7) 물리 모델로 학습")
    c.add_argument("--csv", help="실측 1분 데이터 CSV (T, W, Ta, P 또는 Te)")
    c.add_argument("--quick", action="store_true", help="--sim에서 데이터 분량을 줄여 빠르게")
    c.add_argument("--out", required=True)

    o = sub.add_parser("replay", help="1분 CSV를 오프라인으로 돌려 결과 CSV 저장 (실험·디버그용)")
    o.add_argument("--artifact", required=True)
    o.add_argument("--csv", required=True, help="열: T(또는 T_rep), W, Ta, P(또는 P_rep, bar) 또는 Te")
    o.add_argument("--out", required=True)
    for name, hlp in (("export", "InfluxDB의 측정값을 1분 CSV로 내보낸다 (calibrate --csv 입력용)"),
                      ("evaluate", "InfluxDB의 정답(gt)과 탐지 결과(det)를 비교해 지표를 계산한다")):
        x = sub.add_parser(name, help=hlp)
        x.add_argument("--env-file", help="토큰이 담긴 .env (예: gateway/influx-secrets/read/.env). 토큰은 INFLUX_READ_TOKEN(읽기 전용)을 먼저 쓰고, 없으면 INFLUX_TOKEN")
        x.add_argument("--influx-url")
        x.add_argument("--site", default="lab01")
        x.add_argument("--fridge", default="fr01")
        x.add_argument("--start", required=True, help="Flux 시각 (예: -7d, 2026-12-20T00:00:00Z)")
        x.add_argument("--stop", default="now()", help="Flux 시각 (기본 now()). 에뮬레이터 시각이 미래면 직접 지정")
        x.add_argument("--bucket", default="tele")
        if name == "evaluate":
            x.add_argument("--gt-bucket", default="gt", help="정답 데이터 bucket (기본 gt, 없거나 비면 --bucket)")
            x.add_argument("--out", help="공격 구간별 결과 CSV")
        else:
            x.add_argument("--out", required=True)
            x.add_argument("--exclude-late", action="store_true",
                           help="늦게 도착한(late) 표본을 모두 빼고 내보낸다. 실시간 탐지기는 90초 안에 온 late를 쓰므로 그 입력과는 다를 수 있다 "
                                "(기본: 넣어서 결측 구간을 사후에 채운다, 규약 v1.2)")
    return p


def _influx(args):
    from .influx import Influx
    from .service import read_env_file
    return Influx(url=args.influx_url, env=read_env_file(args.env_file))


def export_main(args):
    from .influx import minute_table
    ix = _influx(args)
    base = f"{args.site}/{args.fridge}"
    pwr = ix.fields(args.bucket, "tele", f"{base}/pwr", args.start, args.stop)
    env = ix.fields(args.bucket, "tele", f"{base}/env", args.start, args.stop)
    m = minute_table(pwr, env, include_late=not args.exclude_late)
    m.to_csv(args.out, index=False)
    days = len(m) / 1440
    print(f"저장: {args.out} ({len(m)}분 = {days:.1f}일, 열 {list(m.columns)})", file=sys.stderr)
    if len(m) and m["late_n"].any():
        what = "뺐다" if args.exclude_late else "넣었다"
        print(f"late 표본이 있는 분 {int((m['late_n'] > 0).sum())}개 (표본 {int(m['late_n'].sum())}개)를 평균에 {what}",
              file=sys.stderr)
    if days < 4:
        print("주의: calibrate --csv에는 정상 운전 4일 이상이 필요하다", file=sys.stderr)


def evaluate_main(args):
    import json

    import pandas as pd

    from .evaluate import evaluate, from_influx
    gt, est, al = from_influx(_influx(args), args.site, args.fridge, args.start, args.stop, args.bucket, args.gt_bucket)
    if gt.empty or (est.empty and al.empty):
        raise SystemExit(f"데이터 없음: gt {len(gt)}행, est {len(est)}행, alarm {len(al)}행 (시간 범위와 bucket 확인)")
    if est.empty:
        print("주의: det/est가 없어 두절 경보만 센다 (전력이 한 번도 오지 않은 기록)", file=sys.stderr)
    r = evaluate(gt, est, al)
    print(json.dumps(r["summary"], ensure_ascii=False, indent=1))
    ep = pd.DataFrame(r["episodes"])
    if len(ep):
        print(ep.to_string(index=False), file=sys.stderr)
    if args.out:
        ep.to_csv(args.out, index=False)


def replay_main(args):
    import pandas as pd

    from ._simlib import sim_core
    from .calibrate import load_artifact
    from .engine import StreamingDetector

    art = load_artifact(args.artifact)
    df = pd.read_csv(args.csv).rename(columns={"T_rep": "T", "P_rep": "P"})
    from .binning import fill_pressure_from_te
    fill_pressure_from_te(df)    # P가 빈 분은 증발기 온도 Te로 (실시간 binning과 같은 규칙)
    eng = StreamingDetector(art)
    rows, events = [], []
    for i, r in enumerate(df.itertuples(index=False)):
        ts = int(getattr(r, "ts", i * 60_000))
        res = eng.process(ts, getattr(r, "T", None), getattr(r, "P", None), r.W, r.Ta)
        if res is None:
            continue
        rows.append({"minute": i, "bin_ts": ts, "T_rep": res.T_rep, "T_est": res.T_est, "method": res.method,
                     "state": res.state, "alarm": res.alarm, **{f"score_{k}": v for k, v in res.scores.items()}})
        events += [{"minute": i, **e} for e in res.events]
    pd.DataFrame(rows).to_csv(args.out, index=False)
    print(f"저장: {args.out} ({len(rows)}분, 경보 이벤트 {len(events)}개)", file=sys.stderr)
    for e in events:
        print(f"  {e['minute']:>5d}분 {e['event']:5s} {e['module']} 원인={e['sensors']}", file=sys.stderr)


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.cmd == "calibrate":
        from .calibrate import main as cal_main
        cal_main(args)
    elif args.cmd == "replay":
        replay_main(args)
    elif args.cmd == "export":
        export_main(args)
    elif args.cmd == "evaluate":
        evaluate_main(args)
    else:
        from .calibrate import load_artifact
        from .service import run_mqtt
        run_mqtt(load_artifact(args.artifact), args)


if __name__ == "__main__":
    main()
