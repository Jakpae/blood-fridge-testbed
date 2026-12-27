# `docs/research/` — 연구 문서 모음

혈액 냉장고 센서 위변조 탐지·복원 실물 테스트베드 연구(이슈 #9)의 선행연구, 위협 모델, 실험 설계, 논문 목차 초안을 관리하는 폴더이다.

> 기준 규약: [`docs/interfaces.md`](../interfaces.md) (v1.6 확정)
> 참고 맥락: [`README.md`](../../README.md), [`simulation/README.md`](../../simulation/README.md), PR #17(`detection/README.md`)
> 작성 기준일: 2026-12-20

## 문서 목록

| 파일 | 내용 | 주요 독자 / 연계 이슈 |
| --- | --- | --- |
| [`literature.md`](literature.md) | 5개 분야 선행연구 **26편**(+ 2026년 냉장설비 원격 제어기 침해 공식 보안 경보 `CERTFR-2026-ALE-012` 1건·슈퍼마켓 및 EFS 실사례 보도 2건)의 3~5줄 요약, 본 연구와의 차이점, 연구 공백 정리. 모든 인용에 직접 열람 확인한 DOI 또는 공식 URL 첨부 | 논문 1~2장, 사람 출처 검수 |
| [`threat-model.md`](threat-model.md) | 신뢰 경계 다이어그램, 핵심 신뢰 가정(**계측 채널 전력 접근 불가 가정 A1** 명시), 2계층 공격자 모델, 공격 표면 및 `verdict` 코드 매핑, **가정 A1이 깨지는 경우를 포함한 범위 밖(Out of Scope) 항목** | 논문 3장, #5 게이트웨이, #8 네트워크 공격 도구 |
| [`experiment-design.md`](experiment-design.md) | 1차 논문 RQ1~RQ3(RQ4 후속 확장) 및 가설, 독립·종속변수, 6개 평가지표군 산식, 반복 횟수·비모수 통계 검정 방법, **#8 네트워크 실험 시나리오 표(EXP-A/B/C, 후속 EXP-D)** 및 **설계 결정 D1~D8 (D1~D6·D8 확정 2026-12-20, D7 보류)** | #8(`network/`) 구현 기준선, 논문 실험 설계 |
| [`paper-outline.md`](paper-outline.md) | 논문 국·영문 가제, 투고 후보 학술지·학회 3곳(국내 2곳 + 국제 1곳), 초록~7장별 핵심 주장·그림/표 계획 및 **후속 확장(EXP-D, Fig. 6, 3단계)** 분리 | 논문 집필 마일스톤 |
| [`paper-draft.md`](paper-draft.md) | 논문 **초록(국문·영문), 1~7장(서론, 관련 연구, 시스템 아키텍처 및 위협 모델, 탐지·복원 엔진, 실험 결과, 논의 및 한계, 결론 및 향후 연구) 및 참고문헌** 초안. 5장에 가상 냉장고 8대 탐색적 시험(5.8절, `#137`)과 C-06 PC 측정(5.9절, `#231`)이 들어 있으며, **실제 ESP32와 실물 냉장고 측정은 아직 없다** | 이슈 #36, #137, #231, 논문 전체 원고 |
| [`isolated-alert-paths.md`](isolated-alert-paths.md) | 격리망(`10.42.0.0/24`, 인터넷 없음) 대체 경보 알림 경로 5종 비교(비용·난이도·격리 유지·장애 시 동작) 및 권장안 제안 *(최종 결정은 사람)* | 이슈 #80, #75 연계 |

## 검토 및 검증 방법

이 폴더는 실행 코드나 자동 테스트 대상이 없으며, 다음 절차로 검수한다(`docs/agent-assignments.md` 교차 리뷰 규칙).

1. **출처 링크 검증**: [`literature.md`](literature.md), [`threat-model.md`](threat-model.md), [`paper-outline.md`](paper-outline.md)에 포함된 모든 DOI(`https://doi.org/...`)와 공식 URL을 직접 열어 실존 여부와 서지 정합성을 확인한다.
2. **인터페이스 규약 정합성 검증**: 토픽(`bft/v1/...`), 노드 ID(`pwr`, `env`, `det`, `gt`), 검증 판정 코드(`malformed`, `unknown_node`, `id_mismatch`, `auth_fail`, `replay`, `late`, `stale`, `future`), 주기(10초 발행, 1분 집계, `tele` 30~3,600초 `late` / 3,600초 초과 `stale`, `det/*` 30초 초과 `stale`, `future=5s`)가 [`docs/interfaces.md`](../interfaces.md) v1.6과 일치하는지 확인한다.
3. **실험 설계 의사결정 반영 현황**: [`experiment-design.md`](experiment-design.md) 7장의 **D1~D6, D8은 확정(2026-12-20, [이슈 #8 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8))**되었고 **D7(ESP32 전력 측정 장비)만 보류(장비 확인 중)** 상태이다. 이슈 #8(`network/`)의 손실률별 실험은 D2·D3·D4·D6을 기준선으로 삼는다.

## 알려진 한계 및 출처 확인 내역

- **2026년 냉장설비 사건 출처 직접 열람 결과 (2026-12-20)**:
  - 공식 경보 [`CERTFR-2026-ALE-012`](https://cert.cyber.gouv.fr/alerte/CERTFR-2026-ALE-012/) 원문(`Incident de sécurité ciblant les contrôleurs à distance des installations de réfrigération`, 2026-10-12~2026-12-01, 대상: `Danfoss AK-SC/AK-SM`, `Copeland xweb`, `Dixell xweb`, 제상 일정 `plages de dégivrage` 점검 권고)을 직접 열람해 확인했으며, 원문에 없는 피해 기관명(슈퍼마켓, EFS)과 엄격히 분리해 인용하였다.
  - BleepingComputer 보도 2건([슈퍼마켓 기사](https://www.bleepingcomputer.com/news/security/cyberattack-shuts-down-refrigerators-at-french-supermarkets/), Sergiu Gatlan, 2026-10-12 / [프랑스 혈액원 EFS 기사](https://www.bleepingcomputer.com/news/security/cyberattack-disrupts-blood-storage-refrigeration-systems-in-france/), Lawrence Abrams, 2026-11-04) 역시 작성 환경(로컬 PowerShell HTTP 200)에서 원문 HTML 본문을 직접 열어 저자·발행일·세부 사실(EFS 냉장설비 공급업체 침해 경유 및 기존 경보 정상 작동)을 대조 확인하였다. 단, 네트워크 환경(클라우드·CI IP 등)에 따라 봇 차단으로 자동 조회가 막힐 수 있으므로 사람 검수 시 일반 웹 브라우저 열람을 권장한다.
- [`paper-outline.md`](paper-outline.md)의 투고 후보 학술지 3곳(J-KICS, JKIISC, IEEE IoTJ)의 최신 Impact Factor, 심사 기간, 정확한 페이지 제한 및 게재료(APC)는 투고 시점에 변동되므로 `(미확인)`으로 표기하였다.
- 2026-12-20 결정([이슈 #8 댓글](https://github.com/Jakpae/blood-fridge-testbed/issues/8))으로 1차 논문 범위(`D1` 안 B: 에뮬레이터 + ESP32 네트워크 실측, 실물 냉장고 EXP-D는 후속 확장)와 후속 실물 실험 안전 범위(`D8`: `env` 위조 + 릴레이 압축기 차단까지 실물 수행, 히터 강제 가동은 에뮬레이터 전용 또는 온도 컷오프 안전장치 필수)가 확정되었으며, **ESP32 전력 측정 장비(`D7`)만 연구실 가용 장비 확인 후 결정(보류)**할 예정이다.
