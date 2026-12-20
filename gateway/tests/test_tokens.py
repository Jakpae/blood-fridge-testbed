"""InfluxDB 초기화와 역할별 접근 경계를 검사한다."""
import os
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest
from dotenv import dotenv_values

from collector.settings import DB
from tools import init_env, init_influx


def test_new_env(tmp_path, monkeypatch):
    template = Path(__file__).parents[1] / ".env.example"
    monkeypatch.chdir(tmp_path)
    Path(".env.example").write_bytes(template.read_bytes())
    init_env.initialize()
    env = dotenv_values(".env")
    assert env["MQTT_COLLECTOR"]
    assert not ({"INFLUX_TOKEN", "INFLUX_PASSWORD", "INFLUX_WRITE_TOKEN", "INFLUX_READ_TOKEN"} & env.keys())
    admin = Path("influx-secrets/admin")
    assert (admin / "password").read_text() != (admin / "token").read_text()
    with pytest.raises(SystemExit):
        init_env.initialize()


def test_migrate(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    Path(".env").write_text("SITE=lab01\nINFLUX_PASSWORD='old password'\nINFLUX_TOKEN=old==\n")
    init_env.initialize(migrate=True)
    assert dotenv_values(".env") == {"SITE": "lab01"}
    assert Path("influx-secrets/admin/token").read_text() == "old=="
    assert Path("influx-secrets/admin/password").read_text() == "old password"
    with pytest.raises(SystemExit):
        init_env.initialize(migrate=True)


def test_permissions_and_restart(tmp_path, monkeypatch):
    auths = {}

    def fake(path, body=None):
        if path.startswith("orgs?"):
            return {"orgs": [{"id": "org"}]}
        if path.startswith("buckets?"):
            if path.endswith("gt"):
                raise HTTPError(path, 404, "gt", {}, None)
            return {"buckets": [{"id": "tele-id"}]}
        if path == "buckets":
            assert body == {"name": "gt", "orgID": "org"}
            return {"id": "gt-id"}
        if path == "authorizations":
            key = f"{len(auths):016x}"
            auths[key] = dict(body, id=key, token="example-" + key, status="active")
            return auths[key]
        return auths[path.split("/")[-1]]

    monkeypatch.setattr(init_influx, "api", fake)
    for action in ("write", "read"):
        (tmp_path / action).mkdir()
    init_influx.initialize(tmp_path)
    init_influx.initialize(tmp_path)
    assert len(auths) == 2
    for action, auth in zip(("write", "read"), auths.values()):
        assert auth["permissions"] == [
            {"action": action, "resource": {"type": "buckets", "id": bid, "orgID": "org"}}
            for bid in ("tele-id", "gt-id")]
        assert dotenv_values(tmp_path / action / ".env") == {
            "INFLUX_" + action.upper() + "_TOKEN": auth["token"]}
    auth["permissions"].append({"action": "write", "resource": {"type": "buckets"}})
    with pytest.raises(SystemExit, match="권한"):
        init_influx.initialize(tmp_path)


@pytest.mark.skipif(os.getenv("LIVE") != "1", reason="실행 중인 게이트웨이 필요")
@pytest.mark.parametrize("bucket", ["tele", "gt"])
def test_cross_role_denied(bucket):
    read = dotenv_values("influx-secrets/read/.env")["INFLUX_READ_TOKEN"]
    write = dotenv_values("influx-secrets/write/.env")["INFLUX_WRITE_TOKEN"]
    for token, path, data, mime in (
        (read, f"write?org=bft&bucket={bucket}", b"permission_test value=1i", "text/plain"),
        (write, "query?org=bft", f'from(bucket:"{bucket}") |> range(start: -1m)'.encode(),
         "application/vnd.flux"),
    ):
        request = Request(DB + "/api/v2/" + path, data,
                          {"Authorization": "Token " + token, "Content-Type": mime})
        with pytest.raises(HTTPError) as denied:
            with urlopen(request, timeout=5):
                pass
        assert denied.value.code in (401, 403, 404)
