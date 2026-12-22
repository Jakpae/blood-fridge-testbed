"""실시간 QoS 1 실험. 매회 빈 네트워크 네임스페이스 두 개와 전용 가상 링크만 쓴다."""
import os
import secrets
import shutil
import subprocess
import sys
import time
from array import array
from collections import Counter
from contextlib import ExitStack, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

import paho.mqtt.client as mqtt
import pandas as pd
from threadpoolctl import threadpool_limits

from detection.binning import GRACE_MS, MinuteBinner
from emulator.runner import TELE_PERIOD_S, TICKS_PER_MIN, VirtualFridge
from emulator.state import BootCounter
from gateway.collector.integrity import verify
from network.impair.netem import impairment

from .loss import MINUTE, RATES, label, model, sample_ages, score, trajectory

TEST, CONTROL = "10.42.0.1", "10.42.0.5"
PERIOD = TELE_PERIOD_S * 1000


def preflight(args):
    if os.getenv("BFT_NETWORK_LIVE") != "1":
        raise ValueError("실시간 전송은 BFT_NETWORK_LIVE=1이 필요합니다")
    if sys.platform != "linux" or os.geteuid() != 0:
        raise ValueError("실시간 전송에는 Linux와 root 권한이 필요합니다")
    if args.jobs != 1:
        raise ValueError("실시간 조건은 순차 실행합니다")
    if args.mode == "edge" and (args.targets != ["env_only"] or tuple(args.rates) != RATES):
        raise ValueError("B-06은 별도의 손실률 없이 env_only에만 적용합니다")
    for tool in ("mosquitto", "tc", "ip"):
        if not shutil.which(tool):
            raise ValueError(f"{tool} 실행 파일이 필요합니다")


def ip(*args):
    subprocess.run(["ip", *args], check=True, timeout=5)


def configure_link(device, address, mac, peer, peer_mac):
    # 긴 지연이 ARP 갱신에도 걸려 MQTT 연결 자체가 끊기지 않도록 양쪽 이웃을 고정한다.
    ip("link", "set", device, "address", mac)
    ip("addr", "add", address + "/30", "dev", device)
    ip("link", "set", device, "up")
    ip("neigh", "replace", peer, "lladdr", peer_mac, "dev", device, "nud", "permanent")


@contextmanager
def links(folder):
    # 브로커와 송신기 양쪽 모두 호스트와 경로를 공유하지 않는다.
    # bft0은 측정용, bft1은 구독 및 대조 채널용이다. 호스트 인터페이스는 받지 않는다.
    config = folder / "mosquitto.conf"
    config.write_text("listener 1883 0.0.0.0\nallow_anonymous true\n", encoding="ascii")
    with ExitStack() as cleanup:
        original = cleanup.enter_context(open("/proc/thread-self/ns/net"))
        os.unshare(os.CLONE_NEWNET)
        cleanup.callback(os.setns, original.fileno(), os.CLONE_NEWNET)
        broker_ns = cleanup.enter_context(open("/proc/thread-self/ns/net"))
        ip("link", "set", "lo", "up")
        broker = cleanup.enter_context(subprocess.Popen(["mosquitto", "-c", str(config)]))
        cleanup.callback(broker.terminate)
        os.unshare(os.CLONE_NEWNET)
        ip("link", "set", "lo", "up")  # paho의 송신 스레드가 127.0.0.1을 사용한다.
        sender_ns = cleanup.enter_context(open("/proc/thread-self/ns/net"))
        for i, address in enumerate((TEST, CONTROL)):
            tx, rx = f"bft{i}", f"rx{i}"
            sender = f"10.42.0.{2 + 4*i}"
            tx_mac, rx_mac = f"02:00:00:00:0{i}:02", f"02:00:00:00:0{i}:01"
            ip("link", "add", tx, "type", "veth", "peer", "name", rx, "netns", str(broker.pid))
            configure_link(tx, sender, tx_mac, address, rx_mac)
            os.setns(broker_ns.fileno(), os.CLONE_NEWNET)
            configure_link(rx, address, rx_mac, sender, tx_mac)
            os.setns(sender_ns.fileno(), os.CLONE_NEWNET)
        if broker.poll() is not None:
            raise RuntimeError("실험 전용 Mosquitto 기동 실패")
        yield


def stop_loop(conn):
    """loop_stop()과 같다. paho 2.1은 스레드가 있는지 확인한 뒤 join()하기 전에 스레드가 끝나면 AttributeError를 낸다.
    이미 끝난 것이므로 넘어간다. 그대로 두면 다 받은 회차의 기록까지 잃는다 (#8)."""
    try:
        conn.loop_stop()
    except AttributeError:
        if conn._thread is not None:
            raise


def client(stack, host, arrivals=None, *, port=1883, fridge_id="fr01"):
    conn = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    ready = Event()

    def connected(c, userdata, flags, code, properties):
        if not code.is_failure:
            if arrivals is None:
                ready.set()
            else:
                c.subscribe(f"bft/v1/lab01/{fridge_id}/+/tele", qos=1)

    def subscribed(c, userdata, mid, codes, properties):
        if codes and codes[0].value == 1:
            ready.set()

    conn.on_connect = connected
    conn.on_subscribe = subscribed
    if arrivals is not None:
        conn.on_message = lambda c, u, m: arrivals.append((time.time_ns() // 1_000_000, m.topic, m.payload))
    conn.connect(host, port, keepalive=180)
    conn.loop_start()
    stack.callback(stop_loop, conn)
    stack.callback(conn.disconnect)
    if not ready.wait(10):
        raise TimeoutError("실험용 MQTT 접속 또는 구독 실패")
    return conn


def transmit(case, data, seed):
    if case.profile.interface != "bft0" or os.getenv("BFT_NETWORK_LIVE") != "1":
        raise ValueError("실시간 측정은 전용 bft0에서만 실행합니다")
    keys = {f"lab01/{case.fridge_id}/{node}": secrets.token_bytes(32) for node in ("env", "pwr")}
    arrivals = []
    with TemporaryDirectory(prefix="bft-qos-") as tmp, links(Path(tmp)), ExitStack() as stack:
        fridge = VirtualFridge("lab01", case.fridge_id, data, keys, BootCounter(tmp), publish_gt=False, seed=seed)
        client(stack, CONTROL, arrivals, fridge_id=case.fridge_id)
        clients = {"env": client(stack, TEST),
                   "pwr": client(stack, TEST if case.target == "both" else CONTROL)}
        with impairment(case.profile):
            start = (time.time_ns() // 1_000_000 // MINUTE + 1) * MINUTE
            for i in range(fridge.n_ticks):
                ts = start + i * PERIOD
                # 펌웨어처럼 10초 평균 구간이 끝났을 때 발행한다.
                time.sleep(max(0, (ts + PERIOD) / 1000 - time.time()))
                for msg in fridge.tick(i, ts):
                    info = clients[msg.topic.split("/")[-2]].publish(msg.topic, msg.payload, qos=1)
                    if info.rc != mqtt.MQTT_ERR_SUCCESS:
                        raise RuntimeError("QoS 1 발행 실패")
            # 마지막 전송의 재시도와 수신을 기다린다. 늦은 도착도 원래 수신 시각으로 평가한다.
            deadline = time.monotonic() + 120
            while time.monotonic() < deadline:
                if len({payload for _, _, payload in arrivals}) == 2 * fridge.n_ticks:
                    break
                time.sleep(.1)
    return start, keys, arrivals


def aggregate(start, minutes, keys, arrivals, *, samples=None, closed_at=None):
    """같은 수신 기록에서 실시간 입력과 저장 후 재집계 입력을 만든다."""
    online, stored = MinuteBinner(GRACE_MS), MinuteBinner()
    online.next_min = stored.next_min = start // MINUTE
    stop = start + minutes * MINUTE
    bins, last, codes, received = [], {}, Counter(), Counter()

    def close_online(now):
        # 수신이 끊겨도 분마다 독립된 기한에 마감한다. 다음 수신 시각까지 미루지 않는다.
        for ts, values in online.close(min(now, stop + GRACE_MS)):
            bins.append((ts, values))
            if closed_at is not None:
                closed_at.append(min(now, ts + MINUTE + GRACE_MS))

    if samples is None:
        samples = {}
    samples.update(env=array("q"), pwr=array("q"))
    for now, topic, payload in arrivals:
        evidence = {}
        code, body = verify(topic, payload, keys, last, now_ms=now, clock="wall", evidence=evidence)
        codes[code] += 1
        role = topic.split("/")[-2]
        if code in ("ok", "late", "stale", "future"):
            samples[role].append(now - evidence["ts"])
        if code not in ("ok", "late"):
            continue
        last[body["id"]] = (body["boot"], body["seq"])
        received[role] += 1
        stored.add(role, body["ts"], body["v"])
        # 마감 시각과 같은 표본은 넣기 전에 닫고, 두 노드가 완성되면 즉시 닫는다.
        close_online(now)
        online.add(role, body["ts"], body["v"])
        close_online(now)
    close_online(stop + GRACE_MS)
    total = codes.total()
    stats = {
        **sample_ages([samples]),
        "msg_received_ratio": received.total() / (minutes * TICKS_PER_MIN * 2),
        "env_received": received["env"], "pwr_received": received["pwr"],
        "late": codes["late"], "stale_drops": codes["stale"],
        "late_ratio": codes["late"] / total if total else None,
        "stale_ratio": codes["stale"] / total if total else None, "grace_drops": online.late,
    }
    return stats, {"online": bins, "stored": stored.close(stop + stored.grace_ms)}


def live_group(task):
    path, kind, seed, trial, profiles = task
    data = trajectory(kind, seed, profiles[0].window_start(seed), profiles[0].fridge_index)
    for case in profiles:
        start, keys, arrivals = transmit(case, data, seed)
        samples, closed_at = {}, []
        stats, views = aggregate(start, len(data), keys, arrivals, samples=samples, closed_at=closed_at)
        rows = []
        for view, bins in views.items():
            frame = pd.DataFrame([v for _, v in bins], dtype=float)
            with threadpool_limits(limits=1):
                metrics = score(model(path), data, frame, start,
                                closed_at=closed_at if view == "online" else None)
            rows.append(dict(**label(case, kind, seed, trial), mode="qos1", clock="wall", view=view,
                             **stats, _ages=samples, env_missing_min=int(frame["T"].isna().sum()),
                             pwr_missing_min=int(frame.W.isna().sum()), **metrics))
        yield rows
