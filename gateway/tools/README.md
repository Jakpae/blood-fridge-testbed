# 실험 도구

gateway/에서 `python tools/init_env.py`로 .env를 한 번 생성한다.
기존 환경은 [전환 절차](../README.md#기존-db-전환)에 따라 `python tools/init_env.py --migrate-influx`를 사용한다.
init_influx.py는 Compose의 buckets에서 자동으로 실행된다. 호스트에서 직접 실행하지 않는다.
게이트웨이 기동 후 `python -m tools.publish`로 env 표본을 발행한다.
발행기는 env 노드와 같은 고정 client ID를 사용한다. 노드가 연결되지 않은 시험 전용 환경에서만 실행한다.
`LIVE=1 python -m pytest -q tests/test_live.py`로 DB 적재를 확인한다.
