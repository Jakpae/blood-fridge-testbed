"""YAML 입력 제한과 #24 CSV 계약을 확인한다."""
import csv
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from network.experiments.runtime import ROOT
from network.experiments.scenario import Scenario

EXAMPLE = Path(__file__).parents[1] / "example.yaml"


def test_example():
    config = Scenario.load(EXAMPLE)
    assert config.fridges == ("fr01", "fr02")
    assert config.minutes == 330 and config.seed == 2026
    assert config.options == ("--attack", "offset", "--at", "250", "--attack-fridge",
                              "fr01", "--attack-len", "80")


@pytest.mark.parametrize("change", [
    {"injection": "external"}, {"command": "other"}, {"measurements": []},
    {"measurements": ["unknown"]}, {"measurements": ["observe", "observe"]},
    {"repeat": True}, {"emulator": {"host": "localhost", "minutes": 5}},
    {"emulator": {"minutes": 5, "speed": 1}}, {"emulator": {"minutes": 5, "fridges": 9}},
    {"emulator": {"minutes": 5, "attack": {"kind": "offset", "at": 5}}},
    {"emulator": {"minutes": 5, "attack": {"kind": "offset", "at": 3, "length": 3}}},
    {"emulator": {"minutes": 5, "attack": {"kind": "missing", "at": 1, "fridge": "fr02"}}},
])
def test_invalid(tmp_path, change):
    path = tmp_path / "scenario.yaml"
    config = yaml.safe_load(EXAMPLE.read_text(encoding="utf-8"))
    path.write_text(yaml.safe_dump(config | change), encoding="utf-8")
    with pytest.raises(ValueError):
        Scenario.load(path)


def read(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


@pytest.mark.skipif(not os.getenv("BFT_SCENARIO_MODELS"), reason="학습한 로컬 모델 필요")
def test_two_fridges(tmp_path):
    output = tmp_path / "result"
    subprocess.run([sys.executable, "-m", "network.experiments", "scenario", str(EXAMPLE),
                    "--output", str(output), "--models", os.environ["BFT_SCENARIO_MODELS"]],
                   check=True, cwd=ROOT, timeout=210)
    first, control = read(output / "impairment_episodes.csv")
    assert first["fridge_id"] == "fr01" and first["cps_attack"] == "offset"
    assert first["sensors_true"] == "T" and first["detected"] == "True"
    assert int(first["delay_min"]) >= 0
    assert float(first["MAE_restored"]) < float(first["MAE_reported"])
    assert first["minutes_evaluated"] == control["minutes_evaluated"] == "330"
    assert control["cps_attack"] == "none" and not control["detected"]
    assert float(control["false_alarms_per_day"]) >= 0
    assert first["msg_received_ratio"] == control["msg_received_ratio"] == "1.0"
    assert first["late_ratio"] == ""
    verdict = read(output / "verdict.csv")
    overhead = read(output / "overhead_metrics.csv")
    assert len(verdict) == len(overhead) == 4
    assert all(r["ok"] == "1980" and not r["stale_ratio"] for r in verdict)
    assert all(r["samples"] == "1980" and float(r["payload_bytes"]) > 0 for r in overhead)
