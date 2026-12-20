"""외부 분석(Duet) 지적 반영: 비ASCII 태그, 학습 데이터 전력 결측 한도, 읽기 전용 토큰."""
import json

import numpy as np
import pandas as pd
import pytest

from detection import calibrate, integrity
from detection.influx import Influx
from detection.service import Signer

T0 = 1_797_724_800_000
KEYS = {"lab01/fr01/pwr": bytes([1]) * 32}
TOPIC = "bft/v1/lab01/fr01/pwr/tele"


def _verifiers():
    out = [pytest.param(integrity._fallback_verify, id="fallback")]
    if integrity.SOURCE == "gateway":
        out.append(pytest.param(integrity.verify, id="gateway"))
    return out


@pytest.mark.parametrize("fn", _verifiers())
@pytest.mark.parametrize("tag", ["é" * 64, "가", "\u0660" * 64])
def test_non_ascii_tag_is_auth_fail_not_crash(fn, tag):
    """비ASCII 태그에서 hmac.compare_digest가 TypeError를 내면 MQTT 수신 루프가 멈춘다. auth_fail로 거부해야 한다."""
    env = json.loads(Signer("lab01/fr01/pwr", KEYS["lab01/fr01/pwr"], 1).seal(T0, {"W": 300.0, "Ta": 22.0}))
    env["tag"] = tag
    payload = json.dumps(env, ensure_ascii=False).encode("utf-8")
    assert fn(TOPIC, payload, KEYS, {}, now_ms=T0, clock="wall") == ("auth_fail", None)


def _csv(path, gap_at=None, gap_len=0, lead=0, days=4.2):
    n = int(days * 1440)
    t = np.arange(n)
    df = pd.DataFrame({"ts": t * 60_000, "T": 4 + 0.5 * np.sin(t / 30), "Te": -8.0,
                       "W": np.where((t // 20) % 2 == 0, 300.0, 5.0), "Ta": 22.0})
    if gap_len:
        df.loc[gap_at:gap_at + gap_len - 1, ["W", "Ta"]] = np.nan
    if lead:
        df.loc[:lead - 1, ["W", "Ta"]] = np.nan
    df.to_csv(path, index=False)


@pytest.mark.parametrize("gap", [calibrate.GAP_FILL_MIN + 1, 180])
def test_long_power_gap_is_rejected(tmp_path, gap):
    """전력이 GAP_FILL_MIN분보다 오래 끊긴 구간은 메우지 않고 다시 내보내라고 멈춘다 (평평한 W로 학습 방지)."""
    _csv(tmp_path / "n.csv", gap_at=2000, gap_len=gap)
    with pytest.raises(SystemExit, match="넘게 비었거나"):
        calibrate.csv_datasets(tmp_path / "n.csv")


def test_short_power_gap_and_late_start_are_filled(tmp_path):
    lim = calibrate.GAP_FILL_MIN
    _csv(tmp_path / "n.csv", gap_at=2000, gap_len=lim, lead=lim)
    tr, va, ca = calibrate.csv_datasets(tmp_path / "n.csv")
    assert not tr[["W", "Ta"]].isna().any().any()


def test_read_token_is_preferred(monkeypatch):
    monkeypatch.delenv("INFLUX_READ_TOKEN", raising=False)
    monkeypatch.delenv("INFLUX_TOKEN", raising=False)
    assert Influx(env={"INFLUX_TOKEN": "admin"}).token == "admin"            # 예전 .env도 그대로 쓴다
    assert Influx(env={"INFLUX_TOKEN": "admin", "INFLUX_READ_TOKEN": "ro"}).token == "ro"
    monkeypatch.setenv("INFLUX_READ_TOKEN", "ro-env")
    assert Influx(env={"INFLUX_TOKEN": "admin"}).token == "ro-env"           # 읽기 토큰이 어디에 있든 먼저
    assert Influx(token="explicit", env={"INFLUX_READ_TOKEN": "ro"}).token == "explicit"
    monkeypatch.delenv("INFLUX_READ_TOKEN")
    with pytest.raises(SystemExit):
        Influx(env={})
