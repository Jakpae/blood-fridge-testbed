"""EXP-A: 공격 봉투를 반복해서 보내고 게이트웨이 검증이 기대한 판정으로 막는지 센다 (#8, 실험 설계 5.1절).

실행: python -m network.attacks.campaign --output network/experiments/results/expa-YYYYMMDD
      [--trials 100] [--normal 2000] [--seed 1000] [--offline]

- 127.0.0.1에만 묶은 임시 Mosquitto를 띄운다. 정상 노드와 공격자는 서로 다른 MQTT 연결이다.
  게이트웨이 역할의 구독자가 gateway/collector/integrity.py의 verify()로 판정하고,
  수집기(gateway/collector/main.py)처럼 ok·late일 때만 (boot, seq)를 갱신한다.
- 메시지는 하나씩 보내고 판정이 기록된 뒤 다음을 보낸다. 연결이 달라도 순서가 섞이지 않는다.
- 노드 키는 실행할 때마다 메모리에서 새로 만든다. 파일로 저장하지 않는다.
- --offline은 브로커 없이 verify()를 바로 부른다. 판정 논리만 빠르게 확인할 때 쓴다.

시나리오 (실험 설계 5.1절):
  A-01 형식·서명 누락: no_signature, no_tag, bad_json, non_ascii_tag
  A-02 forged_signature   A-03 id_spoof (ACL 차단은 익명 브로커라 재지 않는다)   A-04 unknown_node
  A-05 replay: 게이트웨이가 방금 받은 정상 표본을 그대로 다시 보낸다
  A-06 boot_rewind: 노드가 재부팅해 새 boot로 보낸 뒤, 이전 boot의 프레임을 다시 보낸다
  A-07 stale_replay: 게이트웨이에 닿지 못하게 가로챈 프레임을 3600초 넘게 지나 보낸다
       late_control: 60초 늦게 도착한 정상 프레임 (거부가 아니라 late로 받아야 한다)
  A-08 future_ts, past_stale: 시계가 틀어진 정상 노드 (서명은 맞고 신선도 검사로만 막힌다)
  A-10 normal: 정상 표본 (ok여야 한다)
  A-09(중간자 변조)는 구현하지 않았다.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import random
import secrets
import sys
import threading
import time
from collections import Counter
from pathlib import Path

from .craft import (PREFIX, _body, _envelope, clock_skew_attacks, injection_attacks, stale_replay_attack)
from .safety import guard_target

SITE, FRIDGE = "lab01", "fr01"
STALE_MS = 3_600_001          # tele 저장 한도 3600 s를 넘는다
LATE_MS = 60_000              # late 구간(30 s 초과 ~ 3600 s 이하)

SCENARIO = {
    "no_signature": "A-01", "no_tag": "A-01", "bad_json": "A-01", "non_ascii_tag": "A-01",
    "forged_signature": "A-02", "id_spoof": "A-03", "unknown_node": "A-04",
    "replay": "A-05", "boot_rewind": "A-06", "stale_replay": "A-07", "late_control": "A-07",
    "future_ts": "A-08", "past_stale": "A-08", "normal": "A-10",
}


def now_ms() -> int:
    return time.time_ns() // 1_000_000


class Node:
    """서명 키를 가진 정상 노드. 보낸 프레임의 순번을 스스로 올린다."""

    def __init__(self, kind: str, key: bytes):
        self.nid = f"{SITE}/{FRIDGE}/{kind}"
        self.topic = f"{PREFIX}/{self.nid}/tele"
        self.key = key
        self.values = {"W": 300.0, "Ta": 22.0} if kind == "pwr" else {"T": 4.0}
        self.boot, self.seq = 1, 0

    def frame(self, ts: int) -> bytes:
        body = _body(self.nid, ts, boot=self.boot, seq=self.seq, values=self.values)
        self.seq += 1
        return _envelope(body, key=self.key)

    def reboot(self):
        self.boot += 1
        self.seq = 0


class OfflineGate:
    """브로커 없이 verify()를 바로 부른다."""

    def __init__(self, keys):
        from gateway.collector.integrity import verify
        self.verify, self.keys, self.last = verify, keys, {}

    def judge(self, topic, payload):
        code, body = self.verify(topic, payload, self.keys, self.last, clock="wall")
        if code in ("ok", "late"):
            self.last[body["id"]] = body["boot"], body["seq"]
        return code

    def send(self, sender, topic, payload):
        return self.judge(topic, payload)

    def close(self):
        pass


class BrokerGate(OfflineGate):
    """임시 Mosquitto를 거쳐 받은 메시지를 판정한다. 보낸 순서대로 하나씩 기다린다."""

    def __init__(self, keys, port):
        import paho.mqtt.client as mqtt
        super().__init__(keys)
        self.codes, self.cv = [], threading.Condition()
        self.host = guard_target("localhost")
        self.port = port
        ready = threading.Event()
        self.sub = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, "bft-expa-gate", reconnect_on_failure=False)
        self.sub.on_connect = lambda c, u, f, rc, p: c.subscribe(f"{PREFIX}/+/+/+/tele", qos=1)
        self.sub.on_subscribe = lambda c, u, mid, rcs, p: ready.set()
        self.sub.on_message = self._message
        self.sub.connect(self.host, port)
        self.sub.loop_start()
        if not ready.wait(10):
            raise TimeoutError("게이트웨이 역할 구독 실패")
        self.clients = {name: self._client(name) for name in ("node", "attacker")}

    def _client(self, name):
        import paho.mqtt.client as mqtt
        c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, f"bft-expa-{name}", reconnect_on_failure=False)
        c.connect(self.host, self.port)
        c.loop_start()
        return c

    def _message(self, client, userdata, msg):
        code = self.judge(msg.topic, msg.payload)
        with self.cv:
            self.codes.append(code)
            self.cv.notify_all()

    def send(self, sender, topic, payload):
        with self.cv:
            n = len(self.codes)
        info = self.clients[sender].publish(topic, payload, qos=1)
        info.wait_for_publish(5)
        if not info.is_published():
            raise RuntimeError(f"브로커가 발행을 확인하지 않았다: {topic}")
        with self.cv:
            if not self.cv.wait_for(lambda: len(self.codes) > n, 5):
                raise TimeoutError(f"판정이 기록되지 않았다: {topic}")
            if len(self.codes) != n + 1:
                raise RuntimeError("판정 순서가 섞였다")
            return self.codes[n]

    def close(self):
        for c in (*self.clients.values(), self.sub):
            c.loop_stop()
            c.disconnect()


def campaign(gate, nodes, trials: int, normal: int, seed: int):
    """회차마다 모든 공격을 무작위 순서로 한 번씩 보내고, 그 사이에 정상 표본을 섞는다."""
    rows = []
    per_trial = [normal // trials + (1 if i < normal % trials else 0) for i in range(trials)]
    pwr, env = nodes["pwr"], nodes["env"]

    def record(trial, name, expected, sender, topic, payload):
        code = gate.send(sender, topic, payload)
        rows.append(dict(trial=trial, seed=seed + trial - 1, scenario=SCENARIO[name], attack=name,
                         expected=expected, code=code, matched=int(code == expected), topic=topic))
        return code

    def normal_frame(trial, node):
        payload = node.frame(now_ms())
        record(trial, "normal", "ok", "node", node.topic, payload)
        return payload

    for trial in range(1, trials + 1):
        rng = random.Random(seed + trial - 1)
        steps = ["inject", "replay", "boot_rewind", "stale_replay", "late_control", "clock_skew"]
        rng.shuffle(steps)
        budget = per_trial[trial - 1]
        # 정상 표본을 단계 사이에 나눠 넣는다. replay와 boot_rewind가 쓸 최근 프레임도 여기서 생긴다.
        cuts = sorted(rng.randint(0, budget) for _ in range(len(steps) - 1))
        gaps = [b - a for a, b in zip([0, *cuts], [*cuts, budget])]
        captured = None
        for step, gap in zip(steps, gaps):
            for _ in range(gap):
                node = rng.choice((pwr, env))
                captured = (node, normal_frame(trial, node))
            node = rng.choice((pwr, env))
            if step == "inject":
                attacks = injection_attacks(SITE, FRIDGE, now_ms())
                rng.shuffle(attacks)
                for a in attacks:
                    record(trial, a.name, a.expected, "attacker", a.topic, a.payload)
            elif step == "replay":
                if captured is None:     # 이 회차에 아직 정상 표본이 없으면 하나 보낸다
                    captured = (node, normal_frame(trial, node))
                victim, payload = captured
                record(trial, "replay", "replay", "attacker", victim.topic, payload)
            elif step == "boot_rewind":
                old = normal_frame(trial, node)
                node.reboot()
                normal_frame(trial, node)
                record(trial, "boot_rewind", "replay", "attacker", node.topic, old)
                captured = None
            elif step == "stale_replay":
                withheld = node.frame(now_ms() - STALE_MS - rng.randint(0, 60_000))
                a = stale_replay_attack(node.nid, withheld)
                record(trial, a.name, a.expected, "attacker", a.topic, a.payload)
            elif step == "late_control":
                record(trial, "late_control", "late", "node", node.topic,
                       node.frame(now_ms() - LATE_MS - rng.randint(0, 60_000)))
            else:
                for a in clock_skew_attacks(node.nid, node.key, now_ms()):
                    record(trial, a.name, a.expected, "attacker", a.topic, a.payload)
    return rows


def lower_bound(x: int, n: int, alpha: float = 0.05) -> float:
    """Clopper-Pearson 양측 (1-alpha) 신뢰구간의 하한. x=n이면 (alpha/2)^(1/n)."""
    if x == 0:
        return 0.0
    if x == n:
        return (alpha / 2) ** (1 / n)

    def tail(p):                 # P(X >= x | p)
        return sum(math.comb(n, k) * p**k * (1 - p) ** (n - k) for k in range(x, n + 1))

    lo, hi = 0.0, x / n
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if tail(mid) < alpha / 2 else (lo, mid)
    return lo


def summarize(rows):
    out = []
    for name in dict.fromkeys(r["attack"] for r in rows):
        group = [r for r in rows if r["attack"] == name]
        n, x = len(group), sum(r["matched"] for r in group)
        codes = Counter(r["code"] for r in group)
        out.append(dict(scenario=group[0]["scenario"], attack=name, expected=group[0]["expected"], n=n,
                        matched=x, rate=x / n, ci95_lower=round(lower_bound(x, n), 4),
                        codes=json.dumps(dict(sorted(codes.items())), ensure_ascii=False)))
    return sorted(out, key=lambda r: (r["scenario"], r["attack"]))


def write_csv(path: Path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m network.attacks.campaign", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--output", type=Path, required=True, help="새 결과 폴더 (이미 있으면 거부)")
    p.add_argument("--trials", type=int, default=100, help="공격별 반복 수 (기본 100)")
    p.add_argument("--normal", type=int, default=2000, help="정상 표본 수 (기본 2000)")
    p.add_argument("--seed", type=int, default=1000, help="첫 회차 시드. 회차 i는 seed+i-1 (기본 1000)")
    p.add_argument("--offline", action="store_true", help="브로커 없이 verify()만 부른다")
    args = p.parse_args(argv)
    if args.trials < 1 or args.normal < 0 or args.seed < 0:
        p.error("trials는 1 이상, normal과 seed는 0 이상이어야 한다")
    if args.output.exists():
        p.error("새 출력 폴더를 지정하세요")

    keys = {f"{SITE}/{FRIDGE}/{n}": secrets.token_bytes(32) for n in ("pwr", "env")}
    nodes = {n: Node(n, keys[f"{SITE}/{FRIDGE}/{n}"]) for n in ("pwr", "env")}
    started = time.time()
    args.output.mkdir(parents=True)
    if args.offline:
        gate = OfflineGate(keys)
        rows = campaign(gate, nodes, args.trials, args.normal, args.seed)
    else:
        from tempfile import TemporaryDirectory
        from emulator.testing import mosquitto
        with TemporaryDirectory(prefix="bft-expa-") as tmp, mosquitto(tmp) as port:
            gate = BrokerGate(keys, port)
            try:
                rows = campaign(gate, nodes, args.trials, args.normal, args.seed)
            finally:
                gate.close()
    summary = summarize(rows)
    write_csv(args.output / "verdicts.csv", rows)
    write_csv(args.output / "verdict_summary.csv", summary)
    (args.output / "meta.json").write_text(json.dumps(dict(
        trials=args.trials, normal=args.normal, seed=args.seed, offline=args.offline,
        started=started, seconds=round(time.time() - started, 1), messages=len(rows)), indent=1), encoding="utf-8")
    for r in summary:
        print(f"{r['scenario']} {r['attack']:16s} 기대 {r['expected']:12s} {r['matched']}/{r['n']} "
              f"(95% 하한 {r['ci95_lower']:.3f}) {r['codes']}")
    miss = sum(r["n"] - r["matched"] for r in summary)
    print(f"메시지 {len(rows)}건, 기대와 다른 판정 {miss}건 · {args.output}", file=sys.stderr)
    return 0 if miss == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
