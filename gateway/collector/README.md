# 수집기

gateway/에서 `python -m pip install -r requirements.txt` 후 브로커와 DB를 실행하고
`python -m collector.main`으로 시작한다. Compose 수집기와 동시에 실행하지 않는다.
TLS 전용 실행 시 `MQTT_CA=certs/generated/ca.crt`를 설정하면 서버 인증서를 검증하고 8883을 사용한다.
`python -m pytest -q tests/test_integrity.py`로 검증한다.

호스트에서 직접 실행할 때는 `INFLUX_WRITE_TOKEN` 또는 gateway/influx-secrets/write/.env가
필요하다. 두 버킷의 쓰기 권한만 부여한다. [발급과 전환 절차](../README.md#influxdb-초기화와-토큰-분리)를 따른다.

탐지기는 저장소 루트에서 `from gateway.collector.integrity import verify`로 가져온다.
`verify(topic, payload, keys, last, clock="wall")`은 토픽 문자열, 페이로드 bytes,
전체 ID별 32바이트 키 사전과 (boot, seq) 사전을 받아 (판정 코드, body 또는 None)을 반환한다.
선택 인자 evidence에 빈 사전을 전달하면 파싱 가능한 id, boot, seq, ts를 담는다.
거부된 메시지에서도 기록하는 감사용 값이므로 인증 결과로 사용하지 않는다.
`ok`와 `late`는 모두 body를 반환하므로 호출자가 두 경우 모두 last를 갱신한다.
실시간 탐지기는 해당 1분 구간이 닫히기 전에 도착한 `late` 표본도 `ok`와 같이 쓴다.
수집기는 30초를 초과해 늦은 `tele`는 1시간까지, `det/alarm`은 24시간까지 `late`로 받는다.
`det/est`는 30초를 넘으면 `stale`로 거부한다. 수집기는 `late`도 대기열에 넣고 수신 시점의 판정을 보존한다.
자세한 [시간 경계와 저장 방식](../README.md)은 게이트웨이 문서를 참고한다.
가속 시 `clock="message"`를 전달하면 시간 검사를 생략해 `late`가 발생하지 않는다.
