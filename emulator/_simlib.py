"""simulation/ 기준선 모듈을 수정 없이 불러온다.

simulation/의 모듈은 `from config import ...`처럼 최상위 이름으로 서로를 불러오기 때문에,
simulation/ 폴더를 sys.path 앞에 넣고 import한다. (AGENTS.md 2-5: simulation/은 수정하지 않는다)
"""
import sys
from pathlib import Path

SIM_DIR = Path(__file__).resolve().parent.parent / "simulation"
if str(SIM_DIR) not in sys.path:
    sys.path.insert(0, str(SIM_DIR))

import config as sim_config  # noqa: E402
import sim as sim_core  # noqa: E402
import attacks as sim_attacks  # noqa: E402

DAY = sim_config.DAY
PLANT = sim_config.PLANT
FRIDGES = sim_config.FRIDGES
ATTACKS = sim_attacks.ATTACKS
simulate = sim_core.simulate
psat_r134a = sim_core.psat_r134a
tsat_r134a = sim_core.tsat_r134a

__all__ = ["DAY", "PLANT", "FRIDGES", "ATTACKS", "simulate", "psat_r134a", "tsat_r134a",
           "sim_config", "sim_core", "sim_attacks"]
