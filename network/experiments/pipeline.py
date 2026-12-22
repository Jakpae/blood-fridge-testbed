"""로컬 MQTT 실험. 탐지기는 pwr/env만 구독하고 평가기만 정답을 받는다."""
import asyncio
import csv
import hashlib
import json
import sqlite3
import sys
import time
from collections import defaultdict
from contextlib import AsyncExitStack, closing
from pathlib import Path
from tempfile import TemporaryDirectory

import paho.mqtt.client as mqtt

from network.metrics import Observations, topics, verdicts

from . import runtime
from .reports import episode_rows, overhead_rows


class Receiver:
    """구독 승인과 노드별 종료 상태를 기준으로 측정 구간을 정한다."""

    def __init__(self, config, keys, db):
        from emulator.keys import KeyStore

        self.db = db
        db.execute("CREATE TABLE verdict(received INTEGER, topic TEXT, code TEXT, ts INTEGER, payload_sha256 TEXT)")
        store = KeyStore(keys)
        self.keys = {}
        self.observations = {}
        self.evaluation = defaultdict(list)
        self.last = {}
        self.online = set()
        self.remaining = set()
        self.selected = []
        for fridge in config.fridges:
            for topic in topics("lab01", fridge):
                self.observations[topic] = Observations()
            for node in ("pwr", "env", "gt", "det"):
                nid = f"lab01/{fridge}/{node}"
                self.keys[nid] = store.get(nid)
                self.remaining.add(nid)
                kinds = ("est", "alarm", "status") if node == "det" else ("tele", "status")
                self.selected.extend((f"bft/v1/{nid}/{kind}", 1) for kind in kinds)
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, reconnect_on_failure=False)
        self.queue = asyncio.Queue()

    async def connect(self, host, port):
        loop = asyncio.get_running_loop()

        def put(item):
            loop.call_soon_threadsafe(self.queue.put_nowait, item)

        def connected(client, userdata, flags, reason, props):
            self.connect_ms = (time.perf_counter_ns() - begin) / 1e6
            if reason.is_failure or client.subscribe(self.selected)[0] != mqtt.MQTT_ERR_SUCCESS:
                put(False)

        def subscribed(client, userdata, mid, reasons, props):
            put(len(reasons) == len(self.selected) and not any(r.is_failure for r in reasons))

        self.client.on_connect = connected
        self.client.on_subscribe = subscribed
        self.client.on_disconnect = lambda *_: put(False)
        self.client.on_message = lambda c, u, m: put((m.topic, m.payload, time.time_ns() // 1_000_000))
        begin = time.perf_counter_ns()
        self.client.connect(host, int(port))
        self.client.loop_start()
        if await self.queue.get() is not True:
            raise ConnectionError("평가기 구독 실패")

    def close(self):
        self.client.disconnect()
        self.client.loop_stop()

    async def receive(self):
        from gateway.collector.integrity import verify

        entry = await self.queue.get()
        if entry is False:
            raise ConnectionError("평가기 접속 끊김")
        topic, payload, received = entry
        _, _, site, fridge, node, kind = topic.split("/")
        nid = f"{site}/{fridge}/{node}"
        if kind == "status":
            if json.loads(payload)["online"]:
                self.online.add(nid)
            elif nid in self.online:
                self.remaining.discard(nid)
            return
        code, body = verify(topic, payload, self.keys, self.last, clock="message")
        if topic in self.observations:
            self.observations[topic].add(topic, payload, None)
            self.db.execute("INSERT INTO verdict VALUES (?,?,?,?,?)",
                            (received, topic, code, body["ts"] if body else None,
                             hashlib.sha256(payload).hexdigest()))
        if code == "ok":
            self.last[nid] = (body["boot"], body["seq"])
            if node in ("gt", "det"):
                self.evaluation[fridge].append((topic, payload))
        elif node in ("gt", "det") and code != "replay":
            raise ValueError(f"{topic} 평가 입력 검증 실패 {code}")


async def measure(config, folder, keys, models, binary):
    path = folder / "verdict.db"
    async with AsyncExitStack() as stack:
        port = await stack.enter_async_context(runtime.broker(binary, folder))
        db = stack.enter_context(closing(sqlite3.connect(path)))
        receiver = Receiver(config, keys, db)
        stack.callback(receiver.close)
        await receiver.connect(runtime.HOST, port)
        detectors = []
        for fridge in config.fridges:
            detector = await stack.enter_async_context(runtime.child(
                *runtime.PYTHON, "detection", "run", "--artifact", str(models / f"{fridge}.joblib"),
                "--fridge", fridge, "--keys-file", str(keys), "--clock", "message",
                "--state-dir", str(folder / fridge), "--broker", runtime.HOST, "--port", port,
                "--max-minutes", str(config.minutes), "--idle-close-s", "2"))
            detectors.append(detector)
        required = {f"lab01/{f}/det" for f in config.fridges}
        while not required <= receiver.online:
            if any(p.returncode is not None for p in detectors):
                raise RuntimeError("탐지기 시작 실패")
            try:
                await asyncio.wait_for(receiver.receive(), .5)
            except TimeoutError:
                continue
        sender = asyncio.create_task(runtime.emulator(
            "--broker", runtime.HOST, "--port", port, "--speed", "0",
            "--keys-file", str(keys), "--state-dir", str(folder / "emu"),
            "--fridges", str(len(config.fridges)), "--start", config.start,
            "--duration-min", str(config.minutes), "--seed", str(config.seed),
            *config.options))
        try:
            while receiver.remaining:
                if sender.done():
                    sender.result()
                if any(p.returncode not in (0, None) for p in detectors):
                    raise RuntimeError("탐지기 실행 실패")
                try:
                    await asyncio.wait_for(receiver.receive(), .5)
                except TimeoutError:
                    continue
            await sender
        finally:
            if not sender.done():
                sender.cancel()
            await asyncio.gather(sender, return_exceptions=True)
        for detector in detectors:
            if await detector.wait():
                raise RuntimeError("탐지기 종료 오류")
        db.commit()
    return receiver, path


def append_rows(path: Path, rows: list[dict]):
    """첫 결과부터 한 번만 헤더를 쓰고, 새 열이 생기면 기존 행을 보존한다."""
    if not rows:
        return
    columns = dict.fromkeys(key for row in rows for key in row)
    fields = list(columns)
    if path.exists():
        with path.open(encoding="utf-8", newline="") as stream:
            fields = next(csv.reader(stream), [])
        if not columns.keys() <= set(fields):
            # 같은 디스크에서 헤더와 기존 행을 모두 갱신한 뒤 파일을 교체한다.
            fields.extend(key for key in columns if key not in fields)
            with TemporaryDirectory(dir=path.parent) as tmp:
                updated = Path(tmp) / path.name
                with (path.open(encoding="utf-8", newline="") as src,
                      updated.open("x", encoding="utf-8", newline="") as dst):
                    writer = csv.DictWriter(dst, fieldnames=fields)
                    writer.writeheader()
                    writer.writerows(csv.DictReader(src))
                    writer.writerows(rows)
                updated.replace(path)
            return
    with path.open("a", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        if stream.tell() == 0:
            writer.writeheader()
        writer.writerows(rows)


def model_record(fridge, path, generated):
    """모델 파일의 지문과 보정 방식을 남기되, 학습 데이터 경로는 내보내지 않는다."""
    from detection.calibrate import load_artifact

    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
        stream.seek(0)
        meta = load_artifact(stream).get("_meta", {})
    kind = "unknown"
    if meta.get("source") == "csv":
        kind = "csv"
    elif meta.get("source") == "sim" and isinstance(meta.get("quick"), bool):
        kind = "quick" if meta["quick"] else "full"
    return dict(fridge_id=fridge, model_kind=kind, generated=generated, sha256=digest)


async def execute(config, output, models, binary):
    if not binary:
        raise ValueError("Mosquitto가 필요합니다")
    for component in ("emulator", "detection"):
        if not (runtime.ROOT / component / "__main__.py").is_file():
            raise ValueError("#14 에뮬레이터와 #25 탐지 평가 모듈이 필요합니다")
    output.mkdir(parents=True, exist_ok=False)
    with TemporaryDirectory(prefix="bft-study-") as tmp:
        base = Path(tmp)
        generated = models is None
        if generated:
            models = base
            for index, fridge in enumerate(config.fridges):
                async with (
                    asyncio.timeout(max(300, config.timeout)),
                    runtime.child(*runtime.PYTHON, "detection", "calibrate", "--quick",
                                  "--sim", str(index), "--out", str(models / f"{fridge}.joblib"),
                                  stdout=sys.stderr) as proc,
                ):
                    if await proc.wait():
                        raise RuntimeError(f"{fridge} 모델 학습 실패")
        models = models.resolve()
        for fridge in config.fridges:
            if not (models / f"{fridge}.joblib").is_file():
                raise ValueError(f"{fridge} 학습 모델이 없습니다")
        append_rows(output / "models.csv", [
            model_record(fridge, models / f"{fridge}.joblib", generated) for fridge in config.fridges])
        for trial in range(1, config.repeat + 1):
            folder = base / str(trial)
            folder.mkdir()
            keys = folder / ".env"
            async with asyncio.timeout(config.timeout):
                await runtime.emulator("keygen", "--with-det", "--fridges", str(len(config.fridges)),
                                       "--out", str(keys))
                receiver, path = await measure(config, folder, keys, models, binary)
            records = defaultdict(list)
            for index, fridge in enumerate(config.fridges):
                label = {"scenario_id": config.name, "trial": trial, "fridge_id": fridge,
                         "seed": config.seed + 1000 * index}
                selected = topics("lab01", fridge)
                counts = verdicts(path, selected, 0, 2**63 - 1, "message")
                if "verdict" in config.measurements:
                    records["verdict.csv"].extend({**label, **row} for row in counts)
                if "observe" in config.measurements:
                    records["overhead_metrics.csv"].extend(overhead_rows(label, receiver, selected))
                if "evaluate" in config.measurements:
                    records["impairment_episodes.csv"].extend(
                        episode_rows(label, config, receiver.evaluation[fridge], counts))
            for name, rows in records.items():
                append_rows(output / name, rows)
    return 0
