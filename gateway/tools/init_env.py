"""gateway에서 실행한다. 기존 설정은 덮어쓰지 않는다."""
import os
import secrets
from pathlib import Path

with open(".env", "x", opener=lambda p, f: os.open(p, f, 0o600)) as out:
    for line in Path(".env.example").read_text().splitlines():
        print(line + (secrets.token_hex(32) if line.endswith("=") else ""), file=out)
