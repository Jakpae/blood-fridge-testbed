"""원문을 저장하지 않고 MQTT 봉투와 게이트웨이 판정의 통계를 계산한다."""
import json
import math
import re
import sqlite3
import statistics
from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path


def topics(site, fridge):
    if not all(re.fullmatch(r"[A-Za-z0-9_-]+", part) for part in (site, fridge)):
        raise ValueError("site와 fridge에는 영문, 숫자, 밑줄, 하이픈만 허용합니다")
    return [f"bft/v1/{site}/{fridge}/{node}/tele" for node in ("pwr", "env")]


def ages(values):
    """백분위수는 순위 올림 방식이다. 표본이 없으면 CSV에서 비워 둔다."""
    data = sorted(values)
    return {
        "age_max_ms": data[-1] if data else None,
        "age_mean_ms": statistics.mean(data) if data else None,
        "age_median_ms": statistics.median(data) if data else None,
        "age_p95_ms": data[math.ceil(len(data) * .95) - 1] if data else None,
        "age_p99_ms": data[math.ceil(len(data) * .99) - 1] if data else None,
    }


@dataclass
class Observations:
    counts: Counter = field(default_factory=Counter)
    body_bytes: int = 0
    payload_bytes: int = 0
    delays: list = field(default_factory=list)
    sequences: dict = field(default_factory=lambda: defaultdict(set))

    def add(self, topic, payload, received_ms):
        try:
            envelope = json.loads(payload.decode("utf-8"))
            raw = envelope["body"]
            body = json.loads(raw)
            if (not re.fullmatch("[0-9a-f]{64}", envelope["tag"])
                    or topic != f"bft/v1/{body['id']}/tele"
                    or not isinstance(body["v"], dict)
                    or not all(type(body[k]) is int and 0 <= body[k] < 2**63
                               for k in ("boot", "seq", "ts"))):
                raise ValueError
            size = len(raw.encode("utf-8"))
        except (KeyError, ValueError, TypeError, RecursionError):
            self.counts["invalid"] += 1
            return
        self.counts["samples"] += 1
        self.payload_bytes += len(payload)
        self.body_bytes += size
        self.sequences[body["boot"]].add(body["seq"])
        if received_ms is not None:
            self.delays.append(received_ms - body["ts"])

    def summary(self):
        n = self.counts["samples"]
        unique = sum(map(len, self.sequences.values()))
        span = sum(max(s) - min(s) + 1 for s in self.sequences.values())
        return dict(samples=n, invalid=self.counts["invalid"], duplicates=n - unique,
                    seq_missing=span - unique,
                    seq_missing_ratio=(span - unique) / span if span else None,
                    body_bytes_mean=self.body_bytes / n if n else None,
                    payload_bytes_mean=self.payload_bytes / n if n else None,
                    envelope_bytes_mean=(self.payload_bytes - self.body_bytes) / n if n else None,
                    **ages(self.delays))


def verdicts(path: Path, selected, start, stop, clock):
    """gateway/collector/main.py가 기록한 판정을 그대로 집계한다."""
    if start >= stop:
        raise ValueError("조회 종료 시각은 시작 시각보다 커야 합니다")
    counts = {t: Counter() for t in selected}
    delays = defaultdict(list)
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        # 조회 구간 안에서 먼저 도착한 동일 페이로드가 있는 replay만 따로 센다.
        # 다른 판정과 합산하지 않고, 해시가 없는 예전 DB는 미확인으로 남긴다.
        hashes = any(col[1] == "payload_sha256" for col in db.execute("PRAGMA table_info(verdict)"))
        duplicate = Counter()
        unknown = Counter()
        repeated = """CASE WHEN payload_sha256 IS NOT NULL THEN
            row_number() OVER (PARTITION BY topic, payload_sha256 ORDER BY received, rowid) > 1
            END""" if hashes else "NULL"
        rows = db.execute(
            f"SELECT topic, code, received, ts, {repeated} FROM verdict "
            "WHERE topic IN (?, ?) AND received >= ? AND received < ?",
            (*selected, start, stop))
        for topic, code, received, ts, repeated in rows:
            if code == "replay":
                duplicate[topic] += int(repeated == 1)
                unknown[topic] += int(repeated is None)
            counts[topic][code] += 1
            if clock == "wall" and code in ("ok", "late", "stale", "future") and type(ts) is int:
                delays[topic].append(received - ts)
    result = []
    for topic, codes in counts.items():
        total = codes.total()
        known = ("ok", "late", "malformed", "unknown_node", "id_mismatch", "auth_fail",
                 "replay", "stale", "future")
        result.append(dict(topic=topic, clock=clock, start_ms=start, stop_ms=stop,
                           total=total, **{name: codes[name] for name in known},
                           stale_ratio=codes["stale"] / total if total and clock == "wall" else None,
                           late_ratio=codes["late"] / total if total and clock == "wall" else None,
                           replay_duplicate=duplicate[topic], replay_hash_unknown=unknown[topic],
                           other=total - sum(codes[name] for name in known),
                           age_samples=len(delays[topic]), **ages(delays[topic])))
    return result
