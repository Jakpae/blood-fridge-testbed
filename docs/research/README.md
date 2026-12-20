# `docs/research/` — 연구 문서 모음

혈액 냉장고 센서 위변조 탐지·복원 실물 테스트베드 연구(이슈 #9)의 선행연구, 위협 모델, 실험 설계, 논문 목차 초안을 관리하는 폴더이다.

> 기준 규약: [`docs/interfaces.md`](../interfaces.md) (v1 확정)
> 참고 맥락: [`README.md`](../../README.md), [`simulation/README.md`](../../simulation/README.md), PR #17(`detection/README.md`)
> 작성 기준일: 2026-12-20

## 문서 목록

| 파일 | 내용 | 주요 독자 / 연계 이슈 |
| --- | --- | --- |
| [`literature.md`](literature.md) | 5개 분야 선행연구 **25편**(+ 2026년 냉장설비 공격 공식 보안 경보 1건·실사례 보도 2건)의 3~5줄 요약, 본 연구와의 차이점, 연구 공백 정리. 모든 인용에 검증된 DOI 또는 공식 URL 첨부 | 논문 1~2장, 사람 출처 검수 |
| [`threat-model.md`](threat-model.md) | 신뢰 경계 다이어그램, 핵심 신뢰 가정(**계측 채널 전력 접근 불가 가정 A1** 명시), 2계층 공격자 모델, 공격 표면 및 `verdict` 코드 매핑, **가정 A1이 깨지는 경우를 포함한 범위 밖(Out of Scope) 항목** | 논문 3장, #5 게이트웨이, #8 네트워크 공격 도구 |
| [`experiment-design.md`](experiment-design.md) | RQ1~RQ4 및 가설, 독립·종속변수, 6개 평가지표군 산식, 반복 횟수·비모수 통계 검정 방법, **#8 네트워크 실험 시나리오 표(EXP-A/B/C/D)** 및 사람 검토용 **`결정 필요` 항목 8건(D1~D8)** | **사람 검토·승인 필수**, #8(`network/`) 구현 기준선 |
| [`paper-outline.md`](paper-outline.md) | 논문 국·영문 가제, 투고 후보 학술지·학회 3곳(국내 2곳 + 국제 1곳), 초록~7장별 핵심 주장 및 수록 그림·표 계획 | 논문 집필 마일스톤 |

## 검토 및 검증 방법

이 폴더는 실행 코드나 자동 테스트 대상이 없으며, 다음 절차로 검수한다(`docs/agent-assignments.md` 교차 리뷰 규칙).

1. **출처 링크 검증**: [`literature.md`](literature.md), [`threat-model.md`](threat-model.md), [`paper-outline.md`](paper-outline.md)에 포함된 모든 DOI(`https://doi.org/...`)와 공식 URL을 직접 열어 실존 여부와 서지 정합성을 확인한다.
2. **인터페이스 규약 정합성 검증**: 토픽(`bft/v1/...`), 노드 ID(`pwr`, `env`, `det`, `gt`), 검증 실패 코드(`malformed`, `unknown_node`, `id_mismatch`, `auth_fail`, `replay`, `stale`, `future`), 주기(10초 발행, 1분 집계, `stale=30s`, `future=5s`)가 [`docs/interfaces.md`](../interfaces.md)와 일치하는지 확인한다.
3. **실험 설계 의사결정 승인**: [`experiment-design.md`](experiment-design.md) 7장의 **`결정 필요` 항목(D1~D8)**을 사람이 검토·확정한 뒤 이슈 #8(`network/`) 구현을 착수한다.

## 알려진 한계 및 미확인 항목

- [`paper-outline.md`](paper-outline.md)의 투고 후보 학술지 3곳(J-KICS, JKIISC, IEEE IoTJ)의 최신 Impact Factor, 심사 기간, 정확한 페이지 제한 및 게재료(APC)는 투고 시점에 변동되므로 `(미확인)`으로 표기하였다.
- 실물 냉장고 보정 기간 및 공격 재현 안전 범위(`D1`, `D8`), ESP32 전력 측정 장비(`D7`)는 하드웨어 조달(#2) 및 펌웨어(#4) 구현 상황에 맞춰 사람의 최종 결정이 필요하다.
