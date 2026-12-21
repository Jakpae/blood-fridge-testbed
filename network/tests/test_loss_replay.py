"""CI가 수집하는 network/tests에서 실제 보정과 B-09 독립·연속 손실을 검증한다."""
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
                 "--intra", "interp", "--noise", "1", "--burst-ticks", "1", "12",
                 "--seed", "2041", "--output", str(out)]) == 0
    with (out / "impairment_episodes.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 20
    assert all(r["intra"] == "interp" and float(r["noise"]) == 1 for r in rows)
    assert all(r["scenario_id"] == "B-09" and r["minutes_evaluated"] == "330" for r in rows)
    assert all(float(r["late_ratio"]) == float(r["stale_ratio"]) == 0 for r in rows)
    assert all(r["detected"] == "True" and float(r["delay_min"]) >= 0 for r in rows)
    assert all(float(r["MAE_reported"]) > float(r["MAE_restored"]) for r in rows)
    for model, ticks in (("iid", "1"), ("burst", "12")):
        cases = [r for r in rows if r["loss_model"] == model]
        assert all(r["burst_ticks"] == ticks for r in cases)
        assert [float(r["loss_pct"]) for r in cases[::2]] == [0, 1, 5, 10, 20]
        assert float(cases[0]["msg_received_ratio"]) == 1
        assert int(cases[-1]["env_missing_min"]) == (1 if ticks == "1" else 38)
        for one, both in zip(cases[::2], cases[1::2]):
            assert one["env_received"] == both["env_received"]
            assert one["pwr_received"] == "1980"
            assert float(one["msg_received_ratio"]) >= float(both["msg_received_ratio"])
    assert len({r["MAE_restored"] for r in rows if float(r["loss_pct"]) == 0}) == 1
    assert len({r["MAE_restored"] for r in rows if float(r["loss_pct"]) == 20}) > 1
    with (out / "summary.csv").open(encoding="utf-8", newline="") as stream:
        summary = list(csv.DictReader(stream))
    assert len(summary) == 20 and all(float(r["detection_rate"]) == 1 for r in summary)
    with (out / "summary_by_kind.csv").open(encoding="utf-8", newline="") as stream:
        by_kind = list(csv.DictReader(stream))
    controls = {(r["impair_target"], r["burst_ticks"]): r for r in rows if float(r["loss_pct"]) == 0}
    for episode, result in zip(rows, by_kind, strict=True):
        assert result["cps_attack"] == "offset"
        zero = controls[episode["impair_target"], episode["burst_ticks"]]
        for field in ("MAE_restored", "delay_min"):
            delta = float(episode[field]) - float(zero[field])
            assert result[f"delta_{field}_n"] == "1"
            assert float(result[f"delta_{field}_median"]) == pytest.approx(delta)
            assert float(result[f"delta_{field}_mean"]) == pytest.approx(delta)
