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

from .binning import GRACE_MS, MIN_MS, MinuteBinner
from .engine import ENV_LOST_MIN, H, POWER_LOST_MIN, ChannelWatch, StreamingDetector
from .integrity import ACCEPTED
from .integrity import SOURCE as VERIFY_SOURCE
from .integrity import verify

STATE_DIR = Path(__file__).resolve().parent / ".state"
SCORE_DIGITS = 3
RESUME_MAX_GAP_MIN = H    # 재시작 공백이 이 분 수 이하이면 저장한 엔진 상태를 이어 쓴다 (기본: 예열 시간 30분)
BACKDATE_MAX_MS = 15_000  # det/*의 ts는 구간 끝 시각. 이보다 늦게 내보내면 stale(30초)이 되지 않게 발행 시각을 쓴다
RESUME_BACK_MIN = 2       # 첫 메시지가 마지막 처리 분보다 이만큼까지 앞이면 늦은 표본으로 보고 이어 쓴다
CLOCK_JUMP_MIN = 5        # 첫 표본을 기다리는 동안 구간이 기다림 한도보다 이만큼 더 밀리면 시계가 바뀐 것으로 본다 (#207)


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


def _fmt(x) -> str:
    return "-" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.2f}"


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
                 grace_ms=GRACE_MS, log=sys.stderr, now_ms=None, stall_s=10.0, stall_ms=1_800_000, idle_close_s=30.0,
                 monotonic=time.monotonic, last_path: Path | None = None, engine_path: Path | None = None,
                 resume=True, resume_max_gap_min=RESUME_MAX_GAP_MIN, state_every_min=1,
                 power_lost_min=POWER_LOST_MIN, env_lost_min=ENV_LOST_MIN):
        self.site, self.fridge = site, fridge
        self.prefix = f"bft/v1/{site}/{fridge}"
        self.engine = StreamingDetector(art)
        self.lost_min = {"power_lost": power_lost_min, "env_lost": env_lost_min}
        self._reset_watches()
        self.binner = MinuteBinner(grace_ms)
        self.keys = keys
        # 노드별 마지막 (boot, seq). 재시작해도 이어 쓰도록 저장한다 (게이트웨이 counters와 같은 역할)
        self.last_path = Path(last_path) if last_path else None
        self.last = self._load_last()
        self.signer, self.publish = signer, publish
        self._est_ts = self._alarm_ts = 0   # 마지막으로 내보낸 ts. 저장소는 ts가 같으면 덮어쓰므로 겹치지 않게 한다
        self.clock = clock
        # message 시계: 노드마다 따로 진행 시각을 기록한다. 노드별 MQTT 연결은 도착 순서가 서로 달라서
        # 한쪽이 앞서 나가도 다른 쪽 표본이 늦게(late) 버려지지 않게, 가장 늦은 노드를 기준으로 닫는다.
        self.node_ts: dict[str, int] = {}
        self.node_rx: dict[str, float] = {}  # 노드별 마지막 수신 (벽시계, monotonic)
        self.stall_s = stall_s              # 노드 메시지가 이만큼(벽시계) 안 오면 멈춘 것으로 보고 기다리지 않는다
        self.stall_ms = stall_ms            # 메시지 시각으로 이만큼 뒤처지면 무조건 닫는다 (메모리 상한)
        self.idle_close_s = idle_close_s    # 메시지가 이만큼(벽시계) 끊기면 남은 구간을 닫는다
        self._mono = monotonic
        self._first_rx = None
        self._last_rx = monotonic()
        self.verdicts: dict[str, int] = {}
        self.log = log
        self._now = now_ms or (lambda: time.time_ns() // 1_000_000)
        self._lock = threading.Lock()
        self.minutes = 0                    # 이번 실행에서 처리한 분 수 (engine.count는 복원한 분까지 센다)
        # 엔진 상태 (#69): 재시작해도 예열 30분 동안 경보가 꺼지지 않도록 저장했다가 이어 쓴다
        self.engine_path = Path(engine_path) if engine_path else None
        self.resume_max_gap_min = resume_max_gap_min
        self.state_every_min = max(1, int(state_every_min))
        self._since_save = 0
        self.resumed = False                # 저장한 엔진 상태를 이어 쓰는 중인지
        self._resume_pending = False        # message 시계: 첫 tele를 보고 이어 쓸지 정한다
        self.filler_min = None              # 이 분보다 앞선 구간은 탐지기가 꺼져 있던 공백을 메운 구간 (발행하지 않음)
        self.filler = 0                     # 공백을 메운 빈 구간 수
        self._waiting = False               # begin() 뒤 아직 표본을 하나도 받지 못했는지
        if resume and self.engine_path:
            self._load_engine()

    @property
    def topics(self):
        return [f"{self.prefix}/pwr/tele", f"{self.prefix}/env/tele"]

    def begin(self):
        """wall 시계: 첫 표본을 기다리지 않고 지금 분부터 구간을 센다. 구독한 뒤 부른다 (#207).
        그러지 않으면 켤 때부터 두 채널이 모두 끊긴 경우 두절 경보가 울리지 않는다.
        이미 세고 있으면(재접속, 저장한 상태를 이어 쓰는 경우) 아무것도 하지 않는다."""
        with self._lock:
            if self.clock == "wall" and self.binner.next_min is None:
                self.binner.next_min = self._now() // MIN_MS
                self._waiting = True

    def _restart_if_clock_jumped(self, now: int):
        """첫 표본을 기다리는 동안 시계가 크게 바뀌면(NTP 동기, 절전) 지금부터 다시 센다. 그 사이를 빈 구간으로
        메우면 구간이 수천만 개가 될 수 있고, 틀린 시각으로 낸 경보는 게이트웨이가 거부해 알림이 가지 않는다."""
        behind = now // MIN_MS - self.binner.next_min
        if -RESUME_BACK_MIN <= behind <= self.binner.grace_ms // MIN_MS + CLOCK_JUMP_MIN:
            return
        self._say(f"표본을 기다리는 동안 시각이 {behind}분 바뀌었다. 두절 감시를 지금부터 다시 센다")
        self._reset_watches()
        self.binner.next_min = now // MIN_MS
        self._alarm_ts = 0      # 앞선 시각으로 낸 ts를 이어 쓰면 새 경보가 미래 시각(future)으로 거부된다

    def on_message(self, topic: str, payload: bytes):
        with self._lock:
            code, body = verify(topic, payload, self.keys, self.last, now_ms=self._now(), clock=self.clock)
            self.verdicts[code] = self.verdicts.get(code, 0) + 1
            if code not in ACCEPTED:
                return
            self.last[body["id"]] = (body["boot"], body["seq"])
            # 규약 v1.5: late도 자기 1분 구간이 닫히기 전에 왔으면 실시간 모델에 넣는다. 이미 닫힌 구간은 다시 열지 않는다
            # (binner.add가 버린다). 그런 표본의 사후 복원은 export → replay로 한다.
            if self.clock == "wall":
                now = self._now()
                self._close(now)
                if self.binner.next_min is None and body["ts"] // MIN_MS < (now - self.binner.grace_ms) // MIN_MS:
                    self.binner.late += 1     # 켜자마자 받은 오래된 표본. 지난 구간부터 시작하지 않게 버린다
                    return
            node = topic.split("/")[-2]
            if self._resume_pending:
                self._resume_pending = False
                self._resume_check(body["ts"])
            self.binner.add(node, body["ts"], body["v"])
            if self.binner.pending:           # 이미 지난 분이라 버린 표본은 첫 표본으로 치지 않는다
                self._waiting = False
            self.node_ts[node] = max(self.node_ts.get(node, 0), body["ts"])
            self._last_rx = self.node_rx[node] = self._mono()
            if self._first_rx is None:
                self._first_rx = self._last_rx
            if self.clock == "message":
                self._close(self.watermark())

    def watermark(self) -> int:
        """message 시계의 워터마크: 살아 있는 노드들의 최신 ts 중 가장 늦은 값.

        노드별 MQTT 연결은 도착 순서가 서로 달라 한쪽이 몇 분씩 앞설 수 있다 (최대 속도 재생).
        그래서 뒤처진 노드를 기다리되, 그 노드의 메시지가 stall_s초(벽시계) 동안 없으면 멈춘 것으로 보고 뺀다.
        아직 한 번도 안 온 노드는 첫 수신 후 stall_s초까지 기다린다. 메시지 시각 차이가 stall_ms를 넘으면
        (메모리 상한) 무조건 닫는다."""
        if not self.node_ts:
            return 0
        now = self._mono()
        hi = max(self.node_ts.values())
        lo = hi
        for n in self.NODES:
            if n in self.node_ts:
                if now - self.node_rx[n] <= self.stall_s:
                    lo = min(lo, self.node_ts[n])
            elif now - self._first_rx <= self.stall_s:
                lo = hi - self.stall_ms        # 아직 안 온 노드: 시작 직후에는 기다린다
        return max(lo, hi - self.stall_ms)

    def tick(self):
        """1초마다 부른다. 벽시계 모드는 메시지가 끊겨도 구간을 닫고,
        message 모드는 메시지가 idle_close_s 동안 없으면 남은 구간을 마저 닫는다 (유한 재생의 마지막 분)."""
        with self._lock:
            if self.clock == "wall":
                self._close(self._now())
            elif self.binner.pending and self._mono() - self._last_rx > self.idle_close_s:
                self._emit(self.binner.flush())
            elif self.node_ts:
                self._close(self.watermark())   # 멈춘 노드를 빼고 닫을 수 있게 되었는지

    def finish(self):
        """종료 시 남은 구간을 닫는다.

        message 시계(유한 재생)는 남은 구간을 모두 닫는다.
        wall 시계는 지금 닫을 수 있는 구간(분이 끝나고 grace가 지난 구간)만 닫는다. 아직 끝나지 않은 분까지 닫으면
        구간 끝 시각(ts = bin_ts + 60초)이 미래가 되어 게이트웨이가 future로 거부하고, 일부 표본만으로 추정하게 된다 (#17 리뷰)."""
        with self._lock:
            if self.clock == "wall":
                self._close(self._now())
            else:
                self._emit(self.binner.flush())

    def _reset_watches(self):
        self.power = ChannelWatch(self.lost_min["power_lost"], "power_lost")   # 전력 채널 두절 (#82)
        self.env = ChannelWatch(self.lost_min["env_lost"], "env_lost")         # 온도 채널 두절 (#154)

    def _load_last(self) -> dict:
        if self.last_path and self.last_path.exists():
            return {k: tuple(v) for k, v in json.loads(self.last_path.read_text(encoding="utf-8")).items()}
        return {}

    def _save_last(self):
        if self.last_path:
            self.last_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.last_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.last), encoding="utf-8")
            tmp.replace(self.last_path)

    # ---------------------------------------------------------------- 엔진 상태 저장·복원
    def _say(self, msg):
        if self.log:
            print(f"[detector] {msg}", file=self.log, flush=True)

    def _load_engine(self):
        p = self.engine_path
        if not p.exists():
            return
        try:
            st = json.loads(p.read_text(encoding="utf-8"))
            self.engine.load_state(st)
            self.power.load_state(st.get("power_watch"))
            self.env.load_state(st.get("env_watch"))      # #154 이전에 저장한 상태에는 없다
        except (OSError, ValueError, KeyError, TypeError) as e:   # JSONDecodeError, StateMismatch는 ValueError
            self.engine = StreamingDetector(self.engine.art)
            self._reset_watches()
            self._say(f"저장한 엔진 상태를 쓰지 않는다 ({e}). 예열 {H}분부터 다시 시작한다")
            return
        if self.engine.last_bin_ts is None:
            return
        self.resumed = True
        if self.clock == "wall":
            self._resume_check(self._now())
        else:
            self._resume_pending = True       # message 시계는 첫 tele의 ts로 판단한다

    def _resume_check(self, ts_ms: int):
        """복원한 상태를 이어 쓸지 정한다. ts_ms: wall은 지금 시각, message는 재시작 뒤 첫 tele의 ts.
        이어 쓰면 마지막 처리 분 다음 분부터 구간을 닫는다. 탐지기가 꺼져 있던 분은 빈 구간으로 메운다
        (엔진은 연속된 분을 가정한다. 통신이 끊긴 분과 같은 처리다)."""
        nxt = self.engine.last_bin_ts // MIN_MS + 1
        now_min = ts_ms // MIN_MS
        gap = now_min - nxt
        if gap > self.resume_max_gap_min or gap < -RESUME_BACK_MIN:
            why = f"공백 {gap}분 > {self.resume_max_gap_min}분" if gap > 0 else f"시각이 {-gap}분 거꾸로 갔다"
            self.engine = StreamingDetector(self.engine.art)
            self._reset_watches()
            self.resumed = False
            self._say(f"저장한 엔진 상태를 쓰지 않는다 ({why}). 예열 {H}분부터 다시 시작한다")
            return
        self.binner.next_min = nxt
        self.filler_min = now_min
        self._say(f"엔진 상태를 이어 쓴다: {self.engine.count}분 처리한 상태, 경보 {'중' if self.engine.alarm else '없음'}, "
                  f"공백 {max(gap, 0)}분은 빈 구간으로 메운다")

    def save_engine(self):
        if not self.engine_path or self.engine.last_bin_ts is None:
            return
        self.engine_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.engine_path.with_suffix(".tmp")
        st = self.engine.state_dict()
        st["power_watch"] = self.power.state_dict()
        st["env_watch"] = self.env.state_dict()
        tmp.write_text(json.dumps(st, separators=(",", ":")), encoding="utf-8")
        tmp.replace(self.engine_path)
        self._since_save = 0

    def _close(self, watermark):
        if self._waiting:
            self._restart_if_clock_jumped(watermark)
        self._emit(self.binner.close(watermark))

    def _emit(self, bins):
        if bins:
            self._save_last()      # 1분에 한 번 정도
        for bin_ts, v in bins:
            filler = self.filler_min is not None and bin_ts // MIN_MS < self.filler_min
            lost = [(w, kind) for w, has in ((self.power, v["W"] is not None), (self.env, v["T"] is not None))
                    if (kind := w.step(bin_ts, has, outage=filler))]
            res = self.engine.process(bin_ts, v["T"], v["P"], v["W"], v["Ta"])
            ts = self._stamp(bin_ts + MIN_MS)
            if res is None:
                # 전력값이 아직 한 번도 없어 엔진이 돌지 않는 분: det/est는 없지만 채널 두절은 알린다
                self._publish_events(ts, [w.event(kind, T_rep=v["T"]) for w, kind in lost])
                continue
            self.minutes += 1
            self._since_save += 1
            events = res.events + [w.event(kind, T_rep=res.T_rep, T_est=res.T_est) for w, kind in lost]
            if filler:
                # 탐지기가 꺼져 있던 분: 엔진에는 넣지만 발행하지 않는다 (지난 시각이라 게이트웨이가 stale로 거부한다)
                self.filler += 1
                for ev in events:
                    self._say(f"공백 구간의 경보 {ev['event']}: {ev['module']} (발행하지 않음)")
                continue
            self._est_ts = max(ts, self._est_ts + 1)
            self.publish(f"{self.prefix}/det/est", self.signer.seal(self._est_ts, est_values(res)), False)
            self._publish_events(ts, events)
        if self._since_save >= self.state_every_min:
            self.save_engine()

    def _stamp(self, end_ms: int) -> int:
        """det/est, det/alarm의 ts. 구간 끝 시각이지만, 표본을 기다리느라 늦게 내보낼 때는 발행 시각이다 (규약 v1.5).
        구간 끝 시각을 그대로 쓰면 30초가 넘어 게이트웨이가 stale로 거부한다."""
        if self.clock != "wall":
            return end_ms
        now = self._now()
        return now if now - end_ms > BACKDATE_MAX_MS else end_ms

    def _publish_events(self, ts, events):
        for ev in events:
            self._alarm_ts = max(ts, self._alarm_ts + 1)
            self.publish(f"{self.prefix}/det/alarm", self.signer.seal(self._alarm_ts, alarm_values(ev)), False)
            if self.log:
                print(f"[detector] 경보 {ev['event']}: {ev['module']} 원인={ev['sensors']} "
                      f"T_rep={_fmt(ev.get('T_rep'))} T_est={_fmt(ev.get('T_est'))}", file=self.log, flush=True)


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
                          stall_s=args.stall_s, stall_ms=args.stall_ms, idle_close_s=args.idle_close_s,
                          last_path=Path(args.state_dir) / f"last_{site}_{fridge}.json",
                          engine_path=Path(args.state_dir) / f"engine_{site}_{fridge}.json",
                          resume=not args.no_resume, resume_max_gap_min=args.resume_max_gap_min,
                          state_every_min=args.state_every_min, power_lost_min=args.power_lost_min,
                          env_lost_min=args.env_lost_min)

    def on_connect(client, userdata, flags, reason, props):
        if reason.is_failure:
            print(f"[detector] 접속 거부: {reason}", file=sys.stderr)
            return
        client.subscribe([(t, 1) for t in svc.topics])
        svc.begin()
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
            if args.max_minutes and svc.minutes >= args.max_minutes:
                break
    except KeyboardInterrupt:
        pass
    finally:
        if not args.max_minutes:
            svc.finish()
        with svc._lock:
            svc._save_last()     # 남은 구간까지 처리하고 발행한 뒤 끝낸다
            svc.save_engine()
        c.publish(status_topic, b'{"online":false}', qos=1, retain=True).wait_for_publish(5)
        c.disconnect()
        c.loop_stop()
        print(f"[detector] 종료: 처리한 분 {svc.minutes} (엔진 누적 {svc.engine.count}), 판정 {svc.verdicts}, 구간 마감 뒤 도착해 버린 표본 {svc.binner.late}",
              file=sys.stderr)
