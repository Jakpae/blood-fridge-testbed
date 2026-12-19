# MQTT 브로커

gateway/에서 .env를 생성한 뒤 `docker compose up -d --build broker`를 실행한다.
policy.py가 기동할 때마다 계정과 ACL을 생성한다.
`LIVE=1 python -m pytest -q tests/test_live.py -k acl`로 두 포트를 확인한다.
