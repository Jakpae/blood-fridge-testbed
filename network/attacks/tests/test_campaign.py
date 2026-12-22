"""EXP-A 실행기 (network/attacks/campaign.py)."""
import csv

import pytest

from emulator.testing import mosquitto_bin
from network.attacks.campaign import SCENARIO, lower_bound, main


def read(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def check(out, trials, normal):
    rows = read(out / "verdicts.csv")
    summary = {r["attack"]: r for r in read(out / "verdict_summary.csv")}
    assert set(summary) == set(SCENARIO)
    for name, r in summary.items():
        if name != "normal":
            assert int(r["n"]) == trials, name
        assert r["matched"] == r["n"], (name, r["codes"])
    # boot_rewind마다 정상 표본 2건이 더 붙고, 회차에 정상 표본이 없으면 replay 앞에 1건이 더 붙는다
    assert int(summary["normal"]["n"]) >= normal + 2 * trials
    assert all(r["code"] == r["expected"] for r in rows)


def test_offline_all_blocked(tmp_path):
    assert main(["--output", str(tmp_path / "o"), "--trials", "5", "--normal", "40", "--offline"]) == 0
    check(tmp_path / "o", 5, 40)


def test_offline_few_normal(tmp_path):
    """정상 표본이 회차 수보다 적어도 replay에 쓸 프레임을 만든다."""
    assert main(["--output", str(tmp_path / "o"), "--trials", "4", "--normal", "1", "--offline"]) == 0
    check(tmp_path / "o", 4, 1)


def test_existing_output_refused(tmp_path):
    with pytest.raises(SystemExit):
        main(["--output", str(tmp_path), "--offline"])


def test_lower_bound():
    assert lower_bound(100, 100) == pytest.approx(0.9638, abs=1e-4)
    assert lower_bound(0, 10) == 0.0
    # 알려진 값: 8/10의 양측 95% Clopper-Pearson 하한은 0.4439
    assert lower_bound(8, 10) == pytest.approx(0.4439, abs=1e-4)


@pytest.mark.skipif(not mosquitto_bin(), reason="mosquitto(MOSQUITTO_BIN) 없음")
def test_broker_all_blocked(tmp_path):
    assert main(["--output", str(tmp_path / "o"), "--trials", "3", "--normal", "30"]) == 0
    check(tmp_path / "o", 3, 30)
