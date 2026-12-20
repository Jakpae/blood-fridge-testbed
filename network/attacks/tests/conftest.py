import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture(scope="session")
def gateway_verify():
    """게이트웨이 수집기의 verify()를 파일 경로로 불러온다 (gateway/collector/integrity.py).

    공격이 실제로 게이트웨이에서 기대한 verdict로 막히는지 확인하는 기준이다.
    """
    path = ROOT / "gateway" / "collector" / "integrity.py"
    if not path.exists():
        pytest.skip("gateway/collector/integrity.py 없음")
    spec = importlib.util.spec_from_file_location("bft_gateway_integrity_for_attacks", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.verify
