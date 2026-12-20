# hardware/ — 실물 테스트베드 하드웨어 설계 문서

혈액 냉장고 센서 위변조 탐지 실물 테스트베드(이슈 #2)의 하드웨어 설계 문서 모음입니다.
**회로 제작과 AC 220V 배선은 사람이 직접 수행**하며, 이 폴더는 문서만 다룹니다(`AGENTS.md` 2장 6항).

> 기준 규약: [`docs/interfaces.md`](../docs/interfaces.md) (v1 확정, 2026-12-20)
> 조사 날짜: 2026-12-20 (판매처 가격·재고·환율은 변동 가능)

## 문서 목록

| 파일 | 내용 |
|---|---|
| [`BOM.md`](BOM.md) | 부품 리스트(모델번호, 수량, 국내 판매처 URL, 가격, 조사 날짜), 네트워크 실험 관점 게이트웨이 대안, 냉장고 후보 비교(컴프레서 정속형/인버터·재현 가능 공격 열·펠티어 제외 사유), 냉매 압력 센서 검토, 최소/권장 총예산 |
| [`pinmap.md`](pinmap.md) | 전력 노드(`pwr`) 및 환경 노드(`env`)의 ESP32-WROOM-32D 핀 배정표와 회피 핀 근거 (이슈 #4 펌웨어 기준) |
| [`wiring.md`](wiring.md) | Mermaid 블록도 및 ASCII 배선도(AC 220V 측·DC 3.3V/5V 측 분리, PZEM-004T 5V↔3.3V 레벨 변환 포함) |
| [`safety.md`](safety.md) | AC 220V 계측 안전 수칙, CT 비접촉 계측, 절연·퓨즈·외함, R600a 냉매 안전 및 연구실 규정 확인 체크리스트 |
| [`datasheets.md`](datasheets.md) | 주요 부품 데이터시트 링크, 핵심 사양 요약, `docs/interfaces.md` 10초 주기·1 Hz 샘플링 충족 여부 검증 |
| [`bringup.md`](bringup.md) | 실물 노드 단계별 점검(무전원 배선 → 저전압 단독·단선 시험 → #23 펌웨어·NTP·재전송 → 게이트웨이 `verdict=ok`) 및 4일 이상 정상 운전 데이터 수집·내보내기(`detection export`)·보정(`detection calibrate`) 절차서 |

## 활용 및 검증 방법

- **펌웨어 개발(이슈 #4)**: [`pinmap.md`](pinmap.md)의 GPIO 배정과 [`datasheets.md`](datasheets.md)의 비동기 1-Wire 읽기/UART 9600 bps 지침을 `config.h` 기본값으로 사용합니다.
- **구매 전 확인**: [`BOM.md`](BOM.md)에서 `(미확인)` 표시된 항목과 링크의 실시간 가격·재고·VAT 포함 여부·배송비를 사람이 직접 열어 확인한 뒤 발주합니다(`docs/agent-assignments.md` 교차 리뷰 규칙).
- **문서 범위**: 코드나 자동 테스트 대상은 없으며, `docs/interfaces.md`와의 정합성(노드 ID, 측정 항목 키, 주기, 단위) 및 링크·예산 합산 검수로 검증합니다.
