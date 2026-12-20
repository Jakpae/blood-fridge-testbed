"""부팅 카운터 저장 (실물 노드의 NVS에 해당). interfaces.md 3장: boot는 시작할 때마다 1씩 늘어난다."""
from __future__ import annotations

import json
from pathlib import Path

DEFAULT_STATE_DIR = Path(__file__).resolve().parent / ".state"


class BootCounter:
    def __init__(self, state_dir: str | Path = DEFAULT_STATE_DIR):
        self.path = Path(state_dir) / "boot.json"

    def _load(self) -> dict:
        if self.path.exists():
            return json.loads(self.path.read_text(encoding="utf-8"))
        return {}

    def next(self, nid: str) -> int:
        data = self._load()
        data[nid] = int(data.get(nid, 0)) + 1
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(data, indent=1, sort_keys=True), encoding="utf-8")
        return data[nid]
