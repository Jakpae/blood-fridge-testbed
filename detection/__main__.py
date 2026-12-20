"""python -m detection {run | calibrate | replay} ..."""
from __future__ import annotations

import argparse
import sys

from .service import STATE_DIR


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
    r.add_argument("--grace-ms", type=int, default=15_000, help="구간을 닫기 전에 기다리는 시간")
    r.add_argument("--stall-s", type=float, default=10.0,
                   help="message 시계: 한 노드의 메시지가 이만큼(초) 안 오면 멈춘 것으로 보고 기다리지 않는다")
    r.add_argument("--stall-ms", type=int, default=1_800_000,
                   help="message 시계: 노드 간 메시지 시각 차이가 이만큼 벌어지면 무조건 구간을 닫는다 (메모리 상한)")
    r.add_argument("--idle-close-s", type=float, default=30.0,
                   help="message 시계: 메시지가 이만큼(초) 끊기면 남은 구간을 닫는다")
    r.add_argument("--state-dir", default=str(STATE_DIR))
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
    return p


def replay_main(args):
    import pandas as pd

    from ._simlib import sim_core
    from .calibrate import load_artifact
    from .engine import StreamingDetector

    art = load_artifact(args.artifact)
    df = pd.read_csv(args.csv).rename(columns={"T_rep": "T", "P_rep": "P"})
    if "P" not in df and "Te" in df:
        df["P"] = sim_core.psat_r134a(df["Te"].to_numpy(float))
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
    else:
        from .calibrate import load_artifact
        from .service import run_mqtt
        run_mqtt(load_artifact(args.artifact), args)


if __name__ == "__main__":
    main()
