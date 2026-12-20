"""CI가 수집하는 network/tests에서 실제 보정과 B-09 다섯 조건을 검증한다."""
import csv

import pytest

from network.experiments.__main__ import main


def test_loss_replay_without_broker(tmp_path, monkeypatch):
    # 측정 도구만 설치한 환경에서는 생략한다. CI는 experiments 의존성도 설치한다.
    pytest.importorskip("sklearn")
    pytest.importorskip("yaml")
    monkeypatch.delenv("BFT_NETWORK_LIVE", raising=False)
    out = tmp_path / "loss"
    assert main(["loss", "--trials", "1", "--kinds", "offset", "--targets", "env_only", "both",
                 "--seed", "2041", "--output", str(out)]) == 0
    with (out / "impairment_episodes.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 10
    assert all(r["scenario_id"] == "B-09" and r["minutes_evaluated"] == "330" for r in rows)
    assert all(float(r["late_ratio"]) == float(r["stale_ratio"]) == 0 for r in rows)
    assert all(r["detected"] == "True" and float(r["delay_min"]) >= 0 for r in rows)
    assert all(float(r["MAE_reported"]) > float(r["MAE_restored"]) for r in rows)
    assert [float(r["loss_pct"]) for r in rows[::2]] == [0, 1, 5, 10, 20]
    assert float(rows[0]["msg_received_ratio"]) == 1
    assert rows[-1]["env_missing_min"] == "1"
    for one, both in zip(rows[::2], rows[1::2]):
        assert one["env_received"] == both["env_received"]
        assert one["pwr_received"] == "1980"
        assert float(one["msg_received_ratio"]) >= float(both["msg_received_ratio"])
    with (out / "summary.csv").open(encoding="utf-8", newline="") as stream:
        summary = list(csv.DictReader(stream))
    assert len(summary) == 10 and all(float(r["detection_rate"]) == 1 for r in summary)
