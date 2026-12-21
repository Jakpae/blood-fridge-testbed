import json

from emulator.envelope import clean_values, make_body, seal, sign_body, topic
from emulator.keys import KeyStore, env_name, keygen_lines

from spec_verifier import SpecVerifier

KEY = bytes(range(32))
NID = "lab01/fr01/env"


def test_body_is_compact_and_field_order():
    body = make_body(NID, 7, 1532, 1766200000123, {"T": 4.12, "Te": -8.4})
    assert body == '{"id":"lab01/fr01/env","boot":7,"seq":1532,"ts":1766200000123,"v":{"T":4.12,"Te":-8.4}}'


def test_fixed_test_vector():
    """펌웨어(#4)·게이트웨이(#5)와 맞춰 볼 고정 테스트 벡터. 키 = 0x00..0x1f"""
    body = '{"id":"lab01/fr01/env","boot":7,"seq":1532,"ts":1766200000123,"v":{"T":4.12,"Te":-8.4}}'
    assert sign_body(KEY, body) == sign_body(KEY, make_body(NID, 7, 1532, 1766200000123, {"T": 4.12, "Te": -8.4}))
    import hashlib, hmac
    assert sign_body(KEY, body) == hmac.new(KEY, body.encode(), hashlib.sha256).hexdigest()


def test_clean_values_drops_nan_and_none():
    assert clean_values({"T": float("nan"), "Te": None, "P": 1.0}) == {"P": 1.0}


def test_seal_passes_spec_verifier_and_tamper_fails():
    v = SpecVerifier({NID: KEY})
    t = topic("lab01", "fr01", "env", "tele")
    p = seal(KEY, NID, 1, 0, 1000, {"T": 4.0})
    assert v.check(t, p, 1000) == "ok"
    assert v.check(t, p, 1000) == "replay"
    env = json.loads(p)
    env["body"] = env["body"].replace("4.0", "2.0").replace('"seq":0', '"seq":1')
    assert v.check(t, json.dumps(env).encode(), 1000) == "auth_fail"
    assert v.check(topic("lab01", "fr02", "env", "tele"), seal(KEY, NID, 1, 5, 1000, {}), 1000) == "id_mismatch"


def test_keystore(tmp_path, monkeypatch):
    f = tmp_path / "k.env"
    f.write_text("\n".join(keygen_lines([NID])), encoding="utf-8")
    assert len(KeyStore(f).get(NID)) == 32
    assert env_name(NID) == "BFT_KEY_LAB01_FR01_ENV"
    monkeypatch.setenv("BFT_KEY_LAB01_FR01_PWR", KEY.hex())
    assert KeyStore().get("lab01/fr01/pwr") == KEY


def test_key_env_name_matches_gateway():
    """게이트웨이 collector/settings.key()와 같은 변수 이름 (#14 리뷰: 하이픈 처리 불일치)."""
    from emulator.keys import env_name

    # gateway/collector/settings.py key()의 규칙을 옮김 (모듈은 import 시 .env를 읽어서 직접 부르지 않는다)
    gateway_rule = lambda node: "BFT_KEY_" + node.upper().replace("/", "_")
    for nid in ("lab01/fr01/pwr", "lab-01/fr-02/env", "lab_1/fr01/gt"):
        assert env_name(nid) == gateway_rule(nid)


def test_client_ids_match_gateway_accounts():
    """게이트웨이가 계정마다 정한 ID (#135). pwr·env는 firmware/common/node.h와 같은 형식이다."""
    from emulator.publishers import mqtt_client_id

    assert mqtt_client_id("lab01/fr01/pwr") == "lab01-fr01-pwr"
    assert mqtt_client_id("lab01/fr02/env") == "lab01-fr02-env"
    assert mqtt_client_id("lab01/fr01/gt") == "emu-lab01-fr01-gt"
