import hashlib
import hmac
from pathlib import Path


def test_emulator_vector():
    body = b'{"id":"lab01/fr01/env","boot":7,"seq":1532,"ts":1766200000123,"v":{"T":4.12,"Te":-8.4}}'
    tag = hmac.new(bytes(range(32)), body, hashlib.sha256).hexdigest()
    header = Path(__file__).parents[1] / "common" / "protocol.h"
    assert f'"{tag}"' in header.read_text(encoding="utf-8")
