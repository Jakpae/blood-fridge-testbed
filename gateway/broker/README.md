# MQTT 브로커

gateway/에서 .env를 생성한 뒤 `docker compose up -d --build broker`를 실행한다.
policy.py가 기동할 때마다 계정과 ACL을 생성한다.
모든 계정의 [고정 client ID](../README.md#계정과-수집)를 인증 단계에서 확인한다.
`LIVE=1 python -m pytest -q tests/test_live.py -k acl`로 두 포트를 확인한다.
[격리망 TLS 전용 설정](../README.md#격리망에서-8883만-열기)은 기본 설정 파일의 8883 리스너만 쓴다.
기본 Compose에서는 start.sh가 1883 리스너를 추가한다.

선행 작업 `cert-init`이 성공하면 브로커가 [서버 인증서](../certs/README.md)를 검증하고 시작한다.
브로커는 인증서 디렉터리를 읽기 전용으로 사용하며 서버 키만 /run에 복사한다.
