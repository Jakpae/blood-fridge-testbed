"""Compose의 buckets에서만 실행한다. tele와 gt에 한정된 두 권한을 준비한다."""
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def api(path, body=None):
    token = Path("/run/init/token").read_text().strip()
    request = Request("http://influx:8086/api/v2/" + path,
                      data=json.dumps(body).encode() if body is not None else None,
                      headers={"Authorization": "Token " + token, "Content-Type": "application/json"})
    with urlopen(request, timeout=10) as response:
        return json.load(response)


def ensure_token(path, action, org, buckets):
    name = "INFLUX_" + action.upper() + "_TOKEN"
    permissions = [{"action": action, "resource": {"type": "buckets", "id": bid, "orgID": org}}
                   for bid in buckets]
    if path.exists():
        # 2.7.11에서는 관리자 조회로 기존 권한과 저장된 토큰의 일치 여부를 확인할 수 있다.
        header, value = path.read_text().splitlines()
        auth_id = header.removeprefix("# ")
        if len(auth_id) != 16 or not all(c in "0123456789abcdef" for c in auth_id):
            raise SystemExit(f"{name} 권한 ID를 확인하세요.")
        auth = api("authorizations/" + auth_id)
        if value != f"{name}={auth['token']}":
            raise SystemExit(f"{name}이 DB와 일치하지 않습니다.")
    else:
        auth = api("authorizations", {"orgID": org, "description": "bft-" + action,
                                      "permissions": permissions})

    # DB가 응답에 덧붙이는 버킷명과 조직명은 비교에서 제외한다.
    actual = [{"action": p["action"], "resource": {
        k: p["resource"].get(k) for k in ("type", "id", "orgID")}}
        for p in auth["permissions"]]
    if (auth["status"] != "active" or auth["orgID"] != org or not auth["token"]
            or len(actual) != len(permissions) or not all(p in actual for p in permissions)):
        raise SystemExit(f"{name} 권한이 예상과 다릅니다. 초기화를 중단합니다.")
    if not path.exists():
        with NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as temp:
            temp.write(f"# {auth['id']}\n{name}={auth['token']}\n")
            # Linux의 바인드 마운트에서 호스트 초기화 사용자만 읽을 수 있게 한다.
            owner = path.parent.stat()
            if hasattr(os, "fchown"):
                os.fchown(temp.fileno(), owner.st_uid, owner.st_gid)
        os.replace(temp.name, path)


def initialize(root=Path("/run")):
    org = api("orgs?org=bft")["orgs"][0]["id"]
    buckets = []
    for name in ("tele", "gt"):
        try:
            found = api(f"buckets?orgID={org}&name={name}")["buckets"]
        except HTTPError as error:
            if error.code != 404:
                raise
            found = []
        bucket = found[0] if found else api("buckets", {"name": name, "orgID": org})
        buckets.append(bucket["id"])
    for action in ("write", "read"):
        ensure_token(root / action / ".env", action, org, buckets)


if __name__ == "__main__":
    initialize()
