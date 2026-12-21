# 테스트

gateway/에서 `python -m pytest -q`로 단위 테스트를 실행한다.
`python -m pytest -q tests/test_compose_ports.py`는 임시 .env로 기본·EXP-C·TLS의
최종 포트 매핑과 수집기 설정을 확인한다. Compose CLI만 필요하며 컨테이너를 시작하지 않는다.
게이트웨이가 준비되면 `LIVE=1 python -m pytest -q`로 냉장고별 MQTT ACL, InfluxDB 적재와 chrony 응답도 검증한다.
`test_chrony`는 Compose와 같은 `NTP_PORT`(기본 UDP 123)를 사용한다. Windows의 포트 충돌은
[시간 동기화](../README.md#시간-동기화)를 참고한다.
`python -m pytest -q tests/test_tokens.py`는 초기화·기존 설정 전환과 권한 재검사를 확인한다.
LIVE에서는 조회 토큰의 쓰기와 수집기 토큰의 조회가 두 버킷에서 거부되는지도 확인한다.

`python -m pytest -q tests/test_certs.py`는 sh와 OpenSSL로 임시 인증서 발급, CA 키 분리,
기한 경고, 만료 시 기동 거부와 갱신을 확인한다. 실제 배포 키는 사용하지 않는다.
