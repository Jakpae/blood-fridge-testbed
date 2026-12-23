# MQTT 브로커

gateway/에서 .env를 생성한 뒤 `docker compose up -d --build broker`를 실행한다.
policy.py가 기동할 때마다 계정과 ACL을 생성한다.
모든 계정의 [고정 client ID](../README.md#계정과-수집)를 인증 단계에서 확인한다.
`LIVE=1 python -m pytest -q tests/test_live.py -k acl`로 두 포트를 확인한다.
[격리망 TLS 전용 설정](../README.md#격리망에서-8883만-열기)은 기본 설정 파일의 8883 리스너만 쓴다.
기본 Compose에서는 start.sh가 1883 리스너를 추가한다.

선행 작업 `cert-init`이 성공하면 브로커가 [서버 인증서](../certs/README.md)를 검증하고 시작한다.
브로커는 인증서 디렉터리를 읽기 전용으로 사용하며 서버 키만 /run에 복사한다.

## 재시작과 초기화

두 리스너는 같은 `broker-data` 볼륨을 쓴다. 정상 종료하면 지속 세션과 구독, 대기 중인 QoS 1 메시지, retain된 status를 모두 저장한다.
강제 종료나 정전 때는 마지막 저장 이후 약 60초까지 잃을 수 있다. 한 번도 접속해 구독하지 않은 클라이언트에는 대기 메시지가 없다.
클라이언트마다 10만 건 또는 100 MB에 도달하면 새 대기 메시지를 버린다.

저장 파일에는 측정값 등 메시지 본문이 들어간다. 규약대로 발행하면 비밀번호와 HMAC 키는 들어가지 않는다.
인증 정책은 시작마다 별도로 생성한다. 브로커가 꺼진 동안 노드가 죽으면 LWT가 발행되지 않아 재시작 뒤에도 status가 online일 수 있다.
status는 참고용으로만 쓰고 두절 경보로 판단한다.

이전 실험의 대기 메시지를 비우려면 같은 Compose 프로젝트에서 `docker compose down` 후
`docker volume rm <프로젝트명>_broker-data`를 실행하고 기존 옵션으로 다시 기동한다.
프로젝트명은 `docker compose ls`로 종료 전에 확인한다. `down -v`는 InfluxDB와 수집기 상태까지 지우므로 피한다.

Linux에서 Mosquitto와 Dynamic Security 플러그인을 설치하고 gateway/에서
`LIVE=1 python -m pytest -q tests/test_client_ids.py -k restart`로 정상 종료 후 복원을 확인한다.
