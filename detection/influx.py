"""InfluxDB 2 조회 (게이트웨이 #13의 저장 형식 기준).

gateway/README.md의 저장 형식:
  bucket `tele`, measurement `tele` | `est` | `alarm`, 태그 `id`(노드 ID), 시각 = 메시지 ts(ms),
  필드 `boot`, `seq`, 그리고 측정값마다 `v_` 접두사 (예: v_T, v_W, v_T_est). scores는 JSON 문자열.
정답 데이터(gt)는 #19 이후 별도 bucket으로 옮겨질 수 있으므로 bucket을 인자로 받는다.
"""
from __future__ import annotations

import csv
import io
import math
import os
from urllib.request import Request, urlopen

import pandas as pd

from .binning import env_pressure_bar


class Influx:
    def __init__(self, url=None, token=None, org="bft", env: dict | None = None):
        env = env or {}
        self.url = (url or env.get("INFLUX_URL") or os.environ.get("INFLUX_URL") or "http://127.0.0.1:8086").rstrip("/")
        # 조회만 하므로 읽기 전용 토큰(INFLUX_READ_TOKEN)을 먼저 쓴다. 없으면 예전처럼 INFLUX_TOKEN
        self.token = token or next((x for k in ("INFLUX_READ_TOKEN", "INFLUX_TOKEN")
                                    for x in (env.get(k), os.environ.get(k)) if x), None)
        if not self.token:
            raise SystemExit("InfluxDB 토큰이 없다 (--env-file 또는 환경변수의 INFLUX_READ_TOKEN, 없으면 INFLUX_TOKEN)")
        self.org = org

    def query(self, flux: str) -> pd.DataFrame:
        req = Request(f"{self.url}/api/v2/query?org={self.org}", flux.encode("utf-8"),
                      {"Authorization": f"Token {self.token}", "Content-Type": "application/vnd.flux",
                       "Accept": "application/csv"})
        with urlopen(req, timeout=60) as r:
            text = r.read().decode("utf-8")
        rows, header = [], None
        for rec in csv.reader(io.StringIO(text)):
            if not rec or all(x == "" for x in rec):
                header = None          # 테이블 경계
                continue
            if header is None:
                header = rec
                continue
            if rec == header:
                continue
            rows.append(dict(zip(header, rec)))
        df = pd.DataFrame(rows)
        return df.drop(columns=[c for c in ("", "result", "table") if c in df.columns], errors="ignore")

    def fields(self, bucket: str, measurement: str, node_id: str, start: str, stop: str) -> pd.DataFrame:
        """한 노드의 모든 필드를 시각별 한 줄로 (pivot). 시각 열 `ts`는 epoch ms."""
        flux = f'''
from(bucket: "{bucket}")
  |> range(start: {start}, stop: {stop})
  |> filter(fn: (r) => r._measurement == "{measurement}" and r.id == "{node_id}")
  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")
  |> drop(columns: ["_start", "_stop", "_measurement", "id"])
'''
        df = self.query(flux)
        if df.empty:
            return df
        # pandas 3은 날짜 해상도가 ns가 아닐 수 있어서(µs 등) 정수 변환 대신 시간 차이로 ms를 구한다
        t = pd.to_datetime(df.pop("_time"), utc=True, format="ISO8601")
        df["ts"] = ((t - pd.Timestamp(0, tz="UTC")) // pd.Timedelta(milliseconds=1)).astype("int64")
        for c in df.columns:
            if c != "ts":
                df[c] = to_numeric_safe(df[c])   # 숫자 열은 숫자로, 문자열 열(v_attack, v_state 등)은 그대로
        return df.sort_values("ts").reset_index(drop=True)


def to_numeric_safe(s: pd.Series) -> pd.Series:
    out = pd.to_numeric(s, errors="coerce")
    return out if out.notna().any() or s.isna().all() else s


def _num(x):
    try:
        f = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) else f


def late_mask(df: pd.DataFrame) -> pd.Series:
    """규약 v1.2(docs/interfaces.md 7장): 늦게 도착한(late) 표본은 불리언 필드 late=true를 가진다.
    ok 표본에는 필드가 없으므로 pivot 결과에서 빈 값이다."""
    if "late" not in df:
        return pd.Series(False, index=df.index)
    return df["late"].astype(str).str.strip().str.lower().isin(("true", "1", "1.0"))


def minute_table(pwr: pd.DataFrame, env: pd.DataFrame, include_late: bool = True) -> pd.DataFrame:
    """10초 측정값 → UTC 1분 평균 (탐지기의 binning과 같은 규칙: ts 내림).

    late_n 열: 그 분에 해당하는 late 표본 수 (pwr + env). 실시간 탐지기는 90초 안에 온 late만 쓰므로 (규약 v1.5),
    late_n > 0인 분은 실시간과 사후 분석의 입력이 다를 수 있다.
    include_late=True(기본)는 late 표본을 평균에 넣어 결측 구간을 사후에 채운다.
    False는 late를 모두 뺀다.
    """
    late_min = []
    for df in (pwr, env):
        if not df.empty and "ts" in df:
            late_min.append(df.loc[late_mask(df), "ts"] // 60_000)
    late_n = pd.concat(late_min).value_counts() if late_min else pd.Series(dtype="int64")
    if not include_late:
        pwr = pwr[~late_mask(pwr)] if not pwr.empty else pwr
        env = env[~late_mask(env)] if not env.empty else env

    def per_min(df, cols):
        if df.empty:
            return pd.DataFrame(columns=["minute", *cols])
        d = df.copy()
        d["minute"] = d["ts"] // 60_000
        keep = [c for c in cols if c in d]
        for c in keep:
            d[c] = pd.to_numeric(d[c], errors="coerce")
        return d.groupby("minute")[keep].mean().reset_index()

    p = per_min(pwr.rename(columns={"v_W": "W", "v_Ta": "Ta"}), ["W", "Ta"])
    env = env.rename(columns={"v_T": "T", "v_Te": "Te", "v_P": "P_kPa"}).copy()
    if not env.empty:
        # 실시간 MinuteBinner와 같은 규칙: 10초 표본마다 P(kPa)가 있으면 P, 없으면 Te로 압력(bar)을 구한 뒤 평균
        def bar(row):
            v = {"P": _num(row.get("P_kPa")), "Te": _num(row.get("Te"))}
            return env_pressure_bar({k: x for k, x in v.items() if x is not None})
        env["P"] = env.apply(bar, axis=1).astype(float)
    e = per_min(env, ["T", "Te", "P"])
    m = pd.merge(p, e, on="minute", how="outer").sort_values("minute")
    if m.empty:
        return m
    full = pd.DataFrame({"minute": range(int(m.minute.min()), int(m.minute.max()) + 1)})
    m = full.merge(m, on="minute", how="left")
    m["late_n"] = m["minute"].map(late_n).fillna(0).astype("int64")
    m.insert(0, "ts", m.pop("minute") * 60_000)   # P는 이미 simulation 단위(bar)
    return m
