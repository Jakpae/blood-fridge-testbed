# 실험 도구

gateway/에서 `python tools/init_env.py`로 .env를 한 번 생성한다.
게이트웨이 기동 후 `python -m tools.publish`로 env 표본을 발행한다.
`LIVE=1 python -m pytest -q tests/test_live.py`로 DB 적재를 확인한다.
