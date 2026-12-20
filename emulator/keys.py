"""노드별 HMAC 키 관리 (interfaces.md 6장).

키는 환경변수 `BFT_KEY_<노드 ID를 대문자로, '/'는 '_'로>`에 32바이트 hex로 둔다.
예: lab01/fr01/pwr → BFT_KEY_LAB01_FR01_PWR
`--keys-file`로 .env 형식 파일을 줄 수도 있다. 키 파일은 절대 커밋하지 않는다.
"""
from __future__ import annotations

import os
import secrets
from pathlib import Path


def env_name(nid: str) -> str:
    # gateway/collector/settings.key()와 같은 규칙 (같은 .env를 함께 읽는다). 하이픈은 그대로 둔다.
    return "BFT_KEY_" + nid.upper().replace("/", "_")


def read_env_file(path: str | Path) -> dict[str, str]:
    out = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.strip()] = v.strip().strip('"').strip("'")
    return out


class KeyStore:
    def __init__(self, keys_file: str | Path | None = None):
        self._file = read_env_file(keys_file) if keys_file else {}

    def get(self, nid: str) -> bytes:
        name = env_name(nid)
        raw = self._file.get(name) or os.environ.get(name)
        if not raw:
            raise KeyError(
                f"{nid}의 HMAC 키가 없다. 환경변수 {name}를 설정하거나 "
                f"`python -m emulator keygen --out .env`로 키 파일을 만든 뒤 --keys-file로 넘겨라.")
        key = bytes.fromhex(raw)
        if len(key) != 32:
            raise ValueError(f"{name}은 32바이트(hex 64자)여야 한다 (현재 {len(key)}바이트)")
        return key


def keygen_lines(node_ids: list[str]) -> list[str]:
    return [f"{env_name(n)}={secrets.token_hex(32)}" for n in node_ids]
