"""simulation/ 기준선 모듈을 수정 없이 불러온다 (AGENTS.md 2-5).

학습 결과(joblib)는 simulation의 클래스(models.PowerState 등)를 최상위 모듈 이름으로 저장하므로,
불러올 때도 simulation/이 sys.path에 있어야 한다.
"""
import sys
from pathlib import Path

SIM_DIR = Path(__file__).resolve().parent.parent / "simulation"
if str(SIM_DIR) not in sys.path:
    sys.path.insert(0, str(SIM_DIR))

import config as sim_config  # noqa: E402
import detect as sim_detect  # noqa: E402
import models as sim_models  # noqa: E402
import sim as sim_core  # noqa: E402

__all__ = ["SIM_DIR", "sim_config", "sim_detect", "sim_models", "sim_core"]
