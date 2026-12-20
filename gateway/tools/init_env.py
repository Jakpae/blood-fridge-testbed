"""gateway에서 한 번 실행한다. 이전 .env 전환은 --migrate-influx로만 수행한다."""
import argparse
import os
import secrets
from pathlib import Path
from tempfile import NamedTemporaryFile


def private_file(path, content):
    with open(path, "x", encoding="utf-8", opener=lambda p, f: os.open(p, f, 0o600)) as out:
        out.write(content)


def initialize(migrate=False):
    env = Path(".env")
    root = Path("influx-secrets")
    if migrate:
        from dotenv import dotenv_values, unset_key

        old = dotenv_values(env, interpolate=False)
        password, token = old.get("INFLUX_PASSWORD"), old.get("INFLUX_TOKEN")
        if not password or not token:
            raise SystemExit("기존 .env의 INFLUX_PASSWORD와 INFLUX_TOKEN이 필요합니다.")
    else:
        if env.exists():
            raise SystemExit("기존 .env를 덮어쓰지 않습니다.")
        password, token = secrets.token_hex(32), secrets.token_hex(32)
        lines = Path(".env.example").read_text(encoding="utf-8").splitlines()

    root.mkdir(mode=0o700)
    for role in ("admin", "write", "read"):
        (root / role).mkdir(mode=0o700)
    private_file(root / "admin/password", password)
    private_file(root / "admin/token", token)
    if migrate:
        # 두 항목을 모두 제거한 뒤에만 원본을 교체한다.
        with NamedTemporaryFile(dir=root, delete=False) as temp:
            temp.write(env.read_bytes())
        for name in ("INFLUX_PASSWORD", "INFLUX_TOKEN"):
            if not unset_key(temp.name, name)[0]:
                raise SystemExit("기존 .env를 유지했습니다. 초기화 파일을 확인하세요.")
        os.replace(temp.name, env)
    else:
        private_file(env, "".join(line + (secrets.token_hex(32) if line.endswith("=") else "")
                                  + "\n" for line in lines))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--migrate-influx", action="store_true")
    initialize(parser.parse_args().migrate_influx)
