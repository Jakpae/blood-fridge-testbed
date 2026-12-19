# 수집기

gateway/에서 `python -m pip install -r requirements.txt` 후 브로커와 DB를 실행하고
`python -m collector.main`으로 시작한다. Compose 수집기와 동시에 실행하지 않는다.
`python -m pytest -q tests/test_integrity.py`로 검증한다.

탐지기는 저장소 루트에서 `from gateway.collector.integrity import verify`로 가져온다.
`verify(topic, payload, keys, last, clock="wall")`은 토픽 문자열, 페이로드 bytes,
전체 ID별 32바이트 키 사전과 (boot, seq) 사전을 받아 (판정 코드, body 또는 None)을 반환한다.
호출자가 ok일 때만 last를 갱신한다. 가속 시 clock="message"를 전달한다.
