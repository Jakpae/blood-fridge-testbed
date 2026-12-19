"""MQTT 탐지 서비스: pwr/env tele 구독 → 검증 → 1분 집계 → 엔진 → det/est, det/alarm 발행."""
from __future__ import annotations

import hashlib
import hmac
import json
import math
import os
import sys
import threading
import time
from pathlib import Path

from .binning import MinuteBinner
from .engine import StreamingDetector
from .integrity import SOURCE as VERIFY_SOURCE
from .integrity import verify

STATE_DIR = Path(__file__).resolve().parent / ".state"
SCORE_DIGITS = 3


# ---------------------------------------------------------------- 키, 계정, 서명
def read_env_file(path) -> dict:
    out = {}
    if not path:
        return out
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def key_name(nid: str) -> str:
    return "BFT_KEY_" + nid.upper().replace("/", "_").replace("-", "_")


def load_key(nid: str, env: dict) -> bytes:
    raw = env.get(key_name(nid)) or os.environ.get(key_name(nid))
    if not raw:
        raise KeyError(f"{nid}의 HMAC 키({key_name(nid)})가 없다")
    k = bytes.fromhex(raw)
    if len(k) != 32:
        raise ValueError(f"{key_name(nid)}은 32바이트여야 한다")
    return k


def mqtt_credentials(env: dict, fridge: str, node: str = "det"):
    """에뮬레이터와 같은 규칙: MQTT_{FRIDGE}_{NODE}(계정 fr01-det) → MQTT_{NODE}(계정 det)."""
    pw = env.get(f"MQTT_{fridge.upper()}_{node.upper()}") or os.environ.get(f"MQTT_{fridge.upper()}_{node.upper()}")
    if pw:
        return f"{fridge}-{node}", pw
    pw = env.get(f"MQTT_{node.upper()}") or os.environ.get(f"MQTT_{node.upper()}")
    return (node, pw) if pw else None


def next_boot(nid: str, state_dir: Path = STATE_DIR) -> int:
    p = Path(state_dir) / "boot.json"
    data = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    data[nid] = int(data.get(nid, 0)) + 1
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=1, sort_keys=True), encoding="utf-8")
    return data[nid]


def _num(x, digits):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return None
    return round(float(x), digits)


class Signer:
    def __init__(self, nid: str, key: bytes, boot: int):
        self.nid, self.key, self.boot, self.seq = nid, key, boot, 0

    def seal(self, ts_ms: int, values: dict) -> bytes:
        body = json.dumps({"id": self.nid, "boot": self.boot, "seq": self.seq, "ts": ts_ms, "v": values},
                          separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        self.seq += 1
        tag = hmac.new(self.key, body.encode("utf-8"), hashlib.sha256).hexdigest()
        return json.dumps({"body": body, "tag": tag}, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def est_values(res) -> dict:
    v = {"bin_ts": res.bin_ts, "T_rep": _num(res.T_rep, 2), "T_est": _num(res.T_est, 2), "state": res.state,
         "scores": {k: round(float(s), SCORE_DIGITS) for k, s in res.scores.items()}, "alarm": res.alarm}
    return {k: x for k, x in v.items() if x is not None}


def alarm_values(ev: dict) -> dict:
    v = dict(ev)
    v["T_rep"], v["T_est"] = _num(v.get("T_rep"), 2), _num(v.get("T_est"), 2)
    return {k: x for k, x in v.items() if x is not None}


# ---------------------------------------------------------------- 서비스
class DetectorService:
    """MQTT 없이도 테스트할 수 있도록 메시지 처리와 발행을 분리했다. publish(topic, payload, retain) 콜백을 받는다."""

    NODES = ("pwr", "env")

    def __init__(self, art, site, fridge, keys: dict, signer: Signer, publish, clock="wall",
                 grace_ms=15_000, log=sys.stderr, now_ms=None, stall_ms=300_000, idle_close_s=30.0,
                 monotonic=time.monotonic):
        self.site, self.fridge = site, fridge
        self.prefix = f"bft/v1/{site}/{fridge}"
        self.engine = StreamingDetector(art)
        self.binner = MinuteBinner(grace_ms)
        self.keys, self.last = keys, {}
        self.signer, self.publish = signer, publish
        self.clock = clock
        # message 시계: 노드마다 따로 진행 시각을 기록한다. 노드별 MQTT 연결은 도착 순서가 서로 달라서
        # 한쪽이 앞서 나가도 다른 쪽 표본이 늦게(late) 버려지지 않게, 가장 늦은 노드를 기준으로 닫는다.
        self.node_ts: dict[str, int] = {}
        self.stall_ms = stall_ms            # 한 노드가 이만큼(메시지 시각) 뒤처지면 기다리지 않는다
        self.idle_close_s = idle_close_s    # 메시지가 이만큼(벽시계) 끊기면 남은 구간을 닫는다
        self._mono = monotonic
        self._last_rx = monotonic()
        self.verdicts: dict[str, int] = {}
        self.log = log
        self._now = now_ms or (lambda: time.time_ns() // 1_000_000)
        self._lock = threading.Lock()

    @property
    def topics(self):
        return [f"{self.prefix}/pwr/tele", f"{self.prefix}/env/tele"]

    def on_message(self, topic: str, payload: bytes):
        with self._lock:
            code, body = verify(topic, payload, self.keys, self.last, now_ms=self._now(), clock=self.clock)
            self.verdicts[code] = self.verdicts.get(code, 0) + 1
            if code != "ok":
                return
            self.last[body["id"]] = (body["boot"], body["seq"])
            node = topic.split("/")[-2]
            self.binner.add(node, body["ts"], body["v"])
            self.node_ts[node] = max(self.node_ts.get(node, 0), body["ts"])
            self._last_rx = self._mono()
            if self.clock == "message":
                self._close(self.watermark())

    def watermark(self) -> int:
        """message 시계의 워터마크: 노드별 최신 ts 중 가장 늦은 값.
        한 노드가 멈추거나 아직 안 왔으면 가장 앞선 노드에서 stall_ms를 뺀 값까지만 기다린다."""
        if not self.node_ts:
            return 0
        hi = max(self.node_ts.values())
        lo = min(self.node_ts.get(n, hi - self.stall_ms) for n in self.NODES)
        return max(lo, hi - self.stall_ms)

    def tick(self):
        """1초마다 부른다. 벽시계 모드는 메시지가 끊겨도 구간을 닫고,
        message 모드는 메시지가 idle_close_s 동안 없으면 남은 구간을 마저 닫는다 (유한 재생의 마지막 분)."""
        with self._lock:
            if self.clock == "wall":
                self._close(self._now())
            elif self.binner.pending and self._mono() - self._last_rx > self.idle_close_s:
                self._emit(self.binner.flush())

    def finish(self):
        """종료 시 남은 구간을 모두 닫는다."""
        with self._lock:
            self._emit(self.binner.flush())

    def _close(self, watermark):
        self._emit(self.binner.close(watermark))

    def _emit(self, bins):
        for bin_ts, v in bins:
            res = self.engine.process(bin_ts, v["T"], v["P"], v["W"], v["Ta"])
            if res is None:
                continue
            ts = bin_ts + 60_000   # 구간이 끝난 시각에 발행한 추정값
            self.publish(f"{self.prefix}/det/est", self.signer.seal(ts, est_values(res)), False)
            for ev in res.events:
                self.publish(f"{self.prefix}/det/alarm", self.signer.seal(ts, alarm_values(ev)), False)
                if self.log:
                    print(f"[detector] 경보 {ev['event']}: {ev['module']} 원인={ev['sensors']} "
                          f"T_rep={ev['T_rep']:.2f} T_est={ev['T_est']:.2f}", file=self.log, flush=True)


def run_mqtt(art, args):
    import paho.mqtt.client as mqtt

    env = read_env_file(args.keys_file)
    site, fridge = args.site, args.fridge
    keys = {f"{site}/{fridge}/{n}": load_key(f"{site}/{fridge}/{n}", env) for n in ("pwr", "env")}
    det_id = f"{site}/{fridge}/det"
    signer = Signer(det_id, load_key(det_id, env), next_boot(det_id, Path(args.state_dir)))
    status_topic = f"bft/v1/{site}/{fridge}/det/status"

    c = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
                    client_id=f"det-{site}-{fridge}", protocol=mqtt.MQTTv311)
    cred = mqtt_credentials(read_env_file(args.auth_file), fridge) if args.auth_file else None
    if cred:
        c.username_pw_set(*cred)
    if args.tls:
        c.tls_set(ca_certs=args.cafile)
    c.will_set(status_topic, b'{"online":false}', qos=1, retain=True)

    svc = DetectorService(art, site, fridge, keys, signer,
                          publish=lambda t, p, r: c.publish(t, p, qos=1, retain=r),
                          clock=args.clock, grace_ms=args.grace_ms,
                          stall_ms=args.stall_ms, idle_close_s=args.idle_close_s)

    def on_connect(client, userdata, flags, reason, props):
        if reason.is_failure:
            print(f"[detector] 접속 거부: {reason}", file=sys.stderr)
            return
        client.subscribe([(t, 1) for t in svc.topics])
        client.publish(status_topic, json.dumps({"online": True, "fw": "det-0.1.0", "sync": True,
                                                 "clock": args.clock}).encode(), qos=1, retain=True)
        print(f"[detector] 구독 시작 {svc.topics} (검증: {VERIFY_SOURCE}, 시계: {args.clock})", file=sys.stderr)

    c.on_connect = on_connect
    c.on_message = lambda client, u, m: svc.on_message(m.topic, m.payload)
    port = args.port or (8883 if args.tls else 1883)
    c.connect(args.broker, port, 30)
    c.loop_start()
    try:
        while True:
            time.sleep(1)
            svc.tick()
            if args.max_minutes and svc.engine.count >= args.max_minutes:
                break
    except KeyboardInterrupt:
        pass
    finally:
        if not args.max_minutes:
            svc.finish()     # 남은 구간까지 처리하고 발행한 뒤 끝낸다
        c.publish(status_topic, b'{"online":false}', qos=1, retain=True).wait_for_publish(5)
        c.disconnect()
        c.loop_stop()
        print(f"[detector] 종료: 처리한 분 {svc.engine.count}, 판정 {svc.verdicts}, 늦은 메시지 {svc.binner.late}",
              file=sys.stderr)
