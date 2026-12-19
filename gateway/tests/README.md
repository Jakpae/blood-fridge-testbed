# 테스트

gateway/에서 `python -m pytest -q`로 단위 테스트를 실행한다.
게이트웨이가 준비되면 `LIVE=1 python -m pytest -q`로 MQTT ACL과 InfluxDB 적재도 검증한다.
