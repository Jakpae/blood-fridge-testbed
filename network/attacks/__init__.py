"""격리망 MQTT 규약(docs/interfaces.md)에 대한 공격 주입 — 게이트웨이 수집기가
각 공격을 올바른 verdict로 차단하는지 확인하는 방어 검증 도구다.

이 도구는 테스트베드의 MQTT 봉투만 대상으로 한다. 실제 혈액 보관 장비 프로토콜은 다루지 않는다
(AGENTS.md 2-6). 대상은 localhost와 격리망 10.42.0.0/24로만 제한한다 (safety.guard_target).
"""
