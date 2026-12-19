# Blood Fridge Testbed

혈액 냉장고 센서 위변조 탐지를 **실물 테스트베드**로 구현하고, **네트워크 관점(정보통신공학)**으로 확장하는 연구 저장소입니다.

> 출발점: [Jakpae/Blood-fridge-tamper-detection](https://github.com/Jakpae/Blood-fridge-tamper-detection) (2026 ADSA+ 아이디어톤 제출본, 커밋 `e82e665`, 태그 `v1.0-ideathon`)
> 핵심 아이디어: 공격자가 온도 센서 값을 조작해도, 분리된 채널로 계측한 **전력**으로 실제 온도를 역산해 위변조를 탐지하고 복원한다.

## 목표

1. **실물 구현**: 소형 냉장고 + ESP32 + 전력 계측 모듈로 테스트베드 구축, 열모델 계수 실측 보정
2. **실시간 파이프라인**: 센서 노드 → 게이트웨이 → 실시간 탐지 → 대시보드
3. **네트워크 연구**: 이종 채널 분리, OT 프로토콜 공격·방어, 보안 전송 오버헤드, 통신 품질과 탐지 성능의 관계 등

## 폴더 구조

| 폴더 | 내용 |
|---|---|
| `simulation/` | 아이디어톤 시뮬레이션 코드 원본 (기준선, 가급적 수정하지 않음) |
| `emulator/` | 가상 노드: 하드웨어 없이 규약대로 데이터 발행 |
| `detection/` | 실시간 탐지 로직 (simulation에서 포팅) |
| `firmware/` | ESP32 펌웨어 (전력 노드, 온도 노드) |
| `gateway/` | MQTT 브로커 설정, 수집·탐지 서버 |
| `network/` | 공격·방어·성능 측정 실험 |
| `dashboard/` | 대시보드와 알림 |
| `hardware/` | 부품 리스트(BOM), 배선도 |
| `data/` | 실측 데이터 (원본 대용량 데이터는 git에 올리지 않음) |
| `docs/` | 인터페이스 규약(`interfaces.md`), 에이전트 배정, 연구 문서(`research/`) |

## 협업 방식 (AI 에이전트)

- 공통 규칙: [`AGENTS.md`](AGENTS.md)
- 인터페이스 규약 (모든 구성요소의 기준): [`docs/interfaces.md`](docs/interfaces.md)
- 에이전트별 작업 배정: [`docs/agent-assignments.md`](docs/agent-assignments.md)

## 안전 원칙

- 실제 혈액 보관 장비에는 연결하지 않는다. 실험용 냉장고만 사용한다.
- 공격 실험은 연구실 **격리망**에서만 수행한다.
