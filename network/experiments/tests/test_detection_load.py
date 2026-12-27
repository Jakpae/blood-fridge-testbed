"""C-06 부하 측정 도구 (#231): 요약 계산과 짧은 실제 실행."""
import csv

import pytest

pytest.importorskip("psutil")

from network.experiments import detection_load as load
from network.experiments.__main__ import main


def test_summary_separates_one_stream_from_the_whole_minute():
    runs = [[("fr01", [1.0, 5.0], 10.0, 100.0, 2), ("fr02", [4.0, 2.0], 20.0, 120.0, 2)]]
    row = load.summarize(2, runs)
    assert (row["one_p50_ms"], row["one_max_ms"]) == (3.0, 5.0)
    assert (row["all_p50_ms"], row["all_max_ms"], row["minutes"]) == (4.5, 5.0, 2)
    assert row["one_core_percent"] == pytest.approx(30 / 60_000 * 100)
    assert (row["memory_each_mb"], row["memory_total_mb"]) == (120.0, 220.0)


def test_short_run(tmp_path):
    out = tmp_path / "out"
    assert main(["detection-load", "--output", str(out), "--streams", "1", "2", "--minutes", "3", "--repeat", "1",
                 "--jobs", "2"]) == 0
    with (out / "summary.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert [r["streams"] for r in rows] == ["1", "2"]
    assert all(float(r["one_p50_ms"]) > 0 and float(r["memory_each_mb"]) > 0 for r in rows)
    with (out / "minutes.csv").open(encoding="utf-8", newline="") as stream:
        assert len(list(csv.DictReader(stream))) == 3 + 6
