import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture(scope="session")
def art_path(tmp_path_factory):
    """냉장고 0번(에뮬레이터 fr01과 같은 물리값)의 빠른 학습 아티팩트. 세션당 한 번(약 20초)."""
    import joblib
    from detection.calibrate import calibrate, sim_datasets

    p = tmp_path_factory.mktemp("art") / "fr01.joblib"
    tr, va, ca = sim_datasets(0, quick=True)
    joblib.dump(calibrate(tr, va, ca, {"source": "sim", "plant_index": 0, "quick": True}), p)
    return p


@pytest.fixture(scope="session")
def art(art_path):
    from detection.calibrate import load_artifact
    return load_artifact(art_path)
