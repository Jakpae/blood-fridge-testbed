"""냉장고와 회차별로 측정 결과의 열이 달라도 같은 CSV를 읽을 수 있다."""
import csv

from network.experiments.pipeline import append_rows


def test_empty_trial_and_different_fridge_columns(tmp_path):
    path = tmp_path / "episodes.csv"
    append_rows(path, [])
    assert not path.exists()

    append_rows(path, [
        {"trial": 2, "fridge_id": "fr01", "delay_min": 0},
        {"trial": 2, "fridge_id": "fr02", "missing_MAE": 0.2},
    ])
    first = path.read_bytes()
    append_rows(path, [])
    assert path.read_bytes() == first
    append_rows(path, [{"fridge_id": "fr01", "delay_min": 3, "trial": 3}])
    append_rows(path, [{"trial": 4, "fridge_id": "fr02", "MAE_restored": 0.1}])

    with path.open(encoding="utf-8", newline="") as stream:
        assert list(csv.reader(stream)) == [
            ["trial", "fridge_id", "delay_min", "missing_MAE", "MAE_restored"],
            ["2", "fr01", "0", "", ""],
            ["2", "fr02", "", "0.2", ""],
            ["3", "fr01", "3", "", ""],
            ["4", "fr02", "", "", "0.1"],
        ]
