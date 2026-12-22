# Blood Fridge Testbed

혈액 냉장고 센서 위변조 탐지를 **실물 테스트베드**로 구현하고, **네트워크 관점(정보통신공학)**으로 확장하는 연구 저장소입니다.

> 출발점: [Jakpae/Blood-fridge-tamper-detection](https://github.com/Jakpae/Blood-fridge-tamper-detection) (2026 ADSA+ 아이디어톤 제출본, 커밋 `e82e665`, 태그 `v1.0-ideathon`)
> 핵심 아이디어: 공격자가 온도 센서 값을 조작해도, 분리된 채널로 계측한 **전력**으로 실제 온도를 역산해 위변조를 탐지하고 복원한다.

## 목표

1. **실물 구현**: 소형 냉장고, ESP32, 전력 계측 모듈로 테스트베드를 만들고 열모델 계수를 실측으로 보정한다
2. **실시간 파이프라인**: 센서 노드 → 게이트웨이 → 실시간 탐지 → 대시보드
3. **네트워크 연구**: 이종 채널 분리, OT 프로토콜 공격·방어, 보안 전송 오버헤드, 통신 품질과 탐지 성능의 관계

## 시스템 구성

![시스템 구성도: 제어망(비신뢰), 대역 외 전력 계측(신뢰 1), 게이트웨이 TCB(신뢰 2)의 경계와 데이터 흐름](docs/figures/system-architecture-ko.png)

신뢰 경계와 데이터 흐름. 실선은 서명 메시지, 점선은 서명하지 않는 `status`·LWT, 열린 화살촉은 물리·저장·조회 경로다. 논문용 원본은 [`docs/figures/`](docs/figures/README.md)에 있다(한국어 [PDF](docs/figures/system-architecture-ko.pdf)·[SVG](docs/figures/system-architecture-ko.svg), English [PDF](docs/figures/system-architecture-en.pdf)·[SVG](docs/figures/system-architecture-en.svg), 175 mm 2단 폭 기준). 신뢰 구역의 근거는 [`docs/research/threat-model.md`](docs/research/threat-model.md) 2장에 있다.

- 게이트웨이 compose의 서비스는 `broker`, `collector`, `influx`, `chrony`다(#22에서 bucket 초기화 `buckets` 추가). 탐지 엔진과 대시보드는 따로 실행한다.
- 측정값(`tele`)과 탐지 결과(`det/est`, `det/alarm`)는 노드별 HMAC-SHA256으로 서명한다. 온라인 상태(`status`, 접속이 끊길 때의 LWT 포함)는 서명하지 않는 참고용이다.
- 수신 측은 서명, 재전송(`boot`·`seq`), 신선도를 검사한다.
- 자세한 형식은 [`docs/interfaces.md`](docs/interfaces.md) (v1.5)에 있다.

## 진행 현황

> 마지막 갱신: 2026-12-22. 큰 작업이 merge될 때마다 이 절을 갱신한다. 최신 상태는 [열린 PR](https://github.com/Jakpae/blood-fridge-testbed/pulls)과 [이슈](https://github.com/Jakpae/blood-fridge-testbed/issues)를 본다.

상태: ✅ 완료(merge됨) · 🟢 리뷰 통과, merge 대기 · 🔄 작업·리뷰 중 · ⏳ 시작 전·선행 작업 대기 · ❓ 사람 결정 대기

| 단계 | 이슈 | 작업 | 담당 | 상태 |
|---|---|---|---|---|
| M0 | #1 | 인터페이스 규약 v1 → v1.1 (`ts` 기준 명확화) | Claude + 사람 | ✅ 완료 (#12, #15) |
| M1 | #2 | 하드웨어 설계 문서 (BOM, 핀맵, 배선도, 안전 수칙) | Gemini | ✅ 완료 (#16) |
| M1 | #5 | 게이트웨이 (Mosquitto, 수집기, InfluxDB, chrony) | GPT | ✅ 완료 (#13) |
| M1 | #10 | CI (폴더별 테스트, 펌웨어 빌드, 비밀정보 검사, 규칙 검사) | Claude | ✅ 완료 (#18, #26). 펌웨어 전체 빌드 환경·호스트 테스트 추가 (#53) |
| M1 | #3 | 가상 노드 에뮬레이터 | Claude | ✅ 완료 (#14) |
| M1 | #4 | ESP32 펌웨어 (전력·환경 노드) | GPT | ✅ 완료 (#23). 실물 검증은 부품 도착 후 |
| M1 | #9 | 연구 문서 (선행연구, 위협 모델, 실험 설계, 논문 목차) | Gemini | ✅ 완료 (#24) |
| M1 | #34 | 하드웨어 문서 `(미확인)` 48건 확인 | Gemini | ✅ 완료 (#37, 후속 #50) |
| M2 | #6 | 실시간 탐지 엔진 | Claude | ✅ 완료 (#17 → #39) |
| M2 | — | 탐지 평가·InfluxDB 내보내기 도구 | Claude | ✅ 완료 (#25 → #41) |
| M2 | #19 | 게이트웨이 후속 (gt bucket 분리, InfluxDB 장애 복구) | GPT | ✅ 완료 (#22) |
| M2 | #7 | 대시보드와 알림 (Grafana, 텔레그램·메일) | Gemini | ✅ 완료 (#28) |
| M2 | #30 | 게이트웨이 InfluxDB 묶음 전송 | GPT | ✅ 완료 (#44) |
| M2 | #31 | 대시보드 전용 MQTT 계정 (구독만) | GPT | ✅ 완료 (#45) |
| M3 | #8 | 네트워크 측정 (오버헤드, 판정 비율), 실험 실행기 | GPT → Claude (2026-12-22) | 🔄 측정·실행기 (#29), 손실·지연 주입 (#66), 손실률별 B-09 재생·실시간 QoS 1 실행기 (#68) 완료. 분 안 변동·연속 손실 B-09 (#99), 공격 7종·최대 30분 연속 손실 (#120) 완료. 실시간 B-06 완료. 실행기의 새 채점 반영(#156), 실행기의 v1.5 채점(#161, #172) 완료. EXP-A 공격 차단 반복(#163), EXP-C 보안 전송 비용(#162, #171), B-09 재측정, 새 탐지기로 실시간 손실·지연 실험(B-00~B-05, B-07) 완료 (아래 결과). ESP32와 격리망에서의 실측 남음 |
| M3 | #32 | 네트워크 공격·손상 주입 (`network/attacks/`, `network/impair/`) | Claude | ✅ 완료 (담당 변경 #58, 도구 #66, `malformed`·`future` 계열 추가 #92, TLS 접속 #106). 실물 격리망 end-to-end는 하드웨어 후 |
| M3 | #35 | 실물 노드 점검·정상 운전 데이터 수집 절차서 | Gemini | ✅ 완료 (#38) |
| M3 | #49 | 전력 노드 `Ta` 센서로 SHT31(I2C) 지원 | GPT (문서 Gemini) | ✅ 완료 (#52, 하드웨어 문서 #54). 실물 검증은 부품 도착 후 |
| M3 | #36 | 논문 초안 1~2장 (서론, 관련 연구) | Gemini | ✅ 완료 (#46) |
| M3 | #165 | 논문 초안 3~4장 (위협 모델, 시스템 설계), 위협 모델의 규약 v1.5 동기화 | Gemini | ✅ 완료 (#166, #169). 5장(결과)은 #177에서 진행 |
| — | #40 | 논문용 시스템 구성도 (SVG·PDF, 한·영) | GPT | ✅ 완료 (#48) |
| — | #27 | 규약 v1.2: 늦게 도착한 `tele`(30초~1시간)를 `late`로 저장 | Claude + GPT + Gemini | ✅ 완료 (규약 #57, 게이트웨이·네트워크 집계 #63, 대시보드 #61, 탐지기·사후 복원 #64) |
| — | #69 | 탐지기 재시작 뒤 예열 30분 동안 경보가 꺼지는 문제 | Claude | ✅ 완료 (#70) |
| — | #93 | 에뮬레이터 분 안 변동 옵션 (`--intra interp`, `--noise`) | Claude | ✅ 완료 (#94). 공격 직전 표본에 위조값이 섞이던 결함 수정 (#100, #103) |

**외부 분석(Duet) 후속 (2026-12-21)**: 지적 14건을 코드로 확인하고 담당별로 나눴다.

| 이슈 | 작업 | 담당 | 상태 |
|---|---|---|---|
| #72 | 펌웨어 기본 빌드를 TLS로, 브로커 1883을 끄는 8883 전용 운영 설정 | GPT | ✅ 완료 (#77) |
| #73 | 펌웨어 10초 구간 폐기 기준 개선과 폐기율 기록 | GPT | ✅ 완료 (#83). 실물 폐기율은 부품 도착 후 |
| #74 | InfluxDB 토큰 분리 (관리자·쓰기·읽기) | GPT | ✅ 완료 (#85) |
| #78 | 탐지기 견고성 (비ASCII 태그, 학습 데이터 전력 결측 한도, 읽기 전용 토큰) | Claude | ✅ 완료 (#79) |
| #82 | 전력 채널 두절 경보 `power_lost`, 규약 v1.3 | Claude | ✅ 완료 (#87) |
| #88 | 연구 문서를 규약 v1.2와 공격 도구 이름에 맞춤 | Gemini | ✅ 완료 (#89) |
| #80 | 격리망(인터넷 없음) 알림 경로 비교 | Gemini | ❓ 비교 문서 완료 (#81). 경로 선택은 사람 |
| #75 | 알림 전송 실패 시 재시도 대기열 | Gemini | ✅ 완료 (#76) |
| #84 | AC 220V 계측을 시판 라인 분리기 기본으로 | Gemini | ✅ 완료 (#86). 가격·국내 재고·CT 체결 호환은 발주 전 확인 |
| — | `power_lost` 알림 제목 분리, 10분 안 반복 경보 묶기 | Gemini | ✅ 완료 (#97) |

**외부 분석(Duet) 2차 (2026-12-21)**: 새 지적 4건을 코드로 확인했고 모두 맞았다.

| 이슈 | 작업 | 담당 | 상태 |
|---|---|---|---|
| #104 | `main` CI를 커밋마다 끝까지 실행, `compose.tls.yaml` 검사 | Claude | ✅ 완료 (#107) |
| #105 | 공격 주입 도구의 TLS(8883) 접속 | Claude | ✅ 완료 (#106). 실제 TLS 게이트웨이를 상대로 한 시험도 통과 (#8) |
| #108 | 평문 1883은 로컬에만 열고, 격리망 공개는 별도 설정으로 분리 | GPT | ✅ 완료 (#114) |
| #109 | 재시도 대기열이 가득 차도 첫 경보는 남기기 | Gemini | ✅ 완료 (#113). 생략 건수 계산과 안내 재시도 간격도 수정 (#116) |
| #124 | 전력 두절 중 숨은 냉각 가동으로 생기는 탐지기 오경보와 미탐 (#120에서 발견) | Claude | ✅ 완료 (#125). 실제 냉장고에서 5분 기준 확인은 남음 |
| #128 | Windows에서 UDP 123 충돌로 chrony와 수집기가 시작되지 않음 | GPT | ✅ 완료 (#130). Windows는 에뮬레이터 시험에만 대체 포트를 쓴다. 실제 Linux 기기에서의 기동 확인은 남음 |
| #132 | 실시간 실험에서 송신 쪽 `lo`가 꺼져 있고, 지연이 ARP에도 걸려 연결이 끊김 | GPT | ✅ 완료 (#133) |
| #135 | 다른 계정이 노드의 client ID로 접속해 연결을 끊고 대기 표본을 지울 수 있음 | GPT + Claude | ✅ 완료 (게이트웨이 #140, 에뮬레이터·공격 도구 #146, 측정 도구의 수집기 계정 거부 #153) |
| #136 | 전력을 드문드문 끊으면 `power_lost`가 울리지 않음, 규약 v1.4 | Claude | ✅ 완료 (#144) |
| #137 | 실험 채점과 통계 보완 (미탐·대조군 처리, 비열등 한계) | Claude + Gemini + GPT | 🔄 채점 코드(#145), 실험 설계(#142), 실험 실행기 반영(#156), 실행기의 v1.5 채점(#161) 완료. 비열등 한계 확정(2026-12-22: 탐지율 차이 5%p, 평균 지연 증가 1분). B-09 재측정과 판정 완료 (아래 결과) |
| #138 | 장기 운전 대비: CA 개인키 분리, 인증서 만료·IP·키 검사, 시각·저장 공간 점검 | GPT | ✅ 완료 (#143, #151). 기존 게이트웨이는 [CA 키를 한 번 옮겨야](gateway/certs/README.md) 시작된다. Windows에서 전체 기동과 갱신 절차를 확인했고, 실제 Linux 기기 확인은 남음 |
| #139 | 라인 분리기를 쓸 때 전력계 전압 입력 경로와 안전 수칙 | Gemini | ✅ 완료 (#141, #149). 최종 배선과 퓨즈는 전기 안전 담당자가 정한다 |
| #154 | 온도 표본이 20초 넘게 늦으면 실시간 탐지가 경보 없이 멈춤 (B-06에서 발견) | Claude | ✅ 완료 (#157), 규약 v1.5. 대시보드 `env_lost` 표시와 온도 그래프 `v_bin_ts` 기준(#159), 실험 설계서 반영(#160), 실험 채점 반영(#161) 완료. B-06 기록 재채점과 1초 이하 지연의 실시간 측정 완료. 5초 이상 지연을 새 탐지기로 실시간 전송하는 시험은 하지 않음 |

**외부 분석(Duet) 3차와 정상 운전 오경보 (2026-12-22)**

| 이슈 | 작업 | 담당 | 상태 |
|---|---|---|---|
| #170 | 지적 11건: 늦은 경보의 채점, 대조군 기본값, EXP-C 반복 단위, 결과 문구 | Claude + GPT + Gemini | 🔄 채점(#172), 실행기와 EXP-C(#171), README 문구 완료. 두절 경보가 자주 켜졌다 꺼지는 문제(규약 변경, 사람 승인 필요)와 연구 문서 문구 남음 |
| #173 | 정상 운전에서 나는 위변조 오경보 | Claude | 🔄 주된 원인 수정(#174). 남은 오경보의 원인도 확인([기록](https://github.com/Jakpae/blood-fridge-testbed/issues/173#issuecomment-7950715994)), 수정 남음 |

### 남은 merge

- 쌓인 브랜치 PR은 base가 `main`인지 확인하고 merge한다. #17과 #25는 base가 쌓인 브랜치여서 #39, #41로 다시 옮겼다.

### 사람이 정할 것

- **격리망 알림 경로 (#80):** 권장안은 Grafana 로컬 알림 화면과 게이트웨이 부저의 조합이다([`docs/research/isolated-alert-paths.md`](docs/research/isolated-alert-paths.md)). 채택할 경로를 #80에 댓글로 정한다.
- **게이트웨이 기기:** 실물 노드를 붙이는 게이트웨이는 Linux로 정했다(2026-12-21, #128). 연구실에 남는 Raspberry Pi(4 이상, 메모리 4GB 이상, 64비트 OS)나 PC가 있는지 확인한 뒤 정한다. 그 전에는 게이트웨이 부품을 주문하지 않는다.
- **전력계 배선:** 전기 안전 담당자에게 확인받기 전에는 관련 부품을 주문하지 않는다. 확인할 것은 전압 입력 방법(A안·B안), 퓨즈 종류(유리관 35A·세라믹 1,500A), 퓨즈 홀더, 측정 포트의 장기 사용 가능 여부다([`hardware/safety.md`](hardware/safety.md) 6장).
- **실험 설계 D7:** ESP32 전력 측정 장비(USB 전류계 / INA219 / PPK2). 연구실 장비를 확인한 뒤 정한다. 나머지 D1~D8은 2026-12-20에 정했다([#8 결정 기록](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7888817017)). D1은 안 B로, 1차 논문은 에뮬레이터와 ESP32 네트워크 실측 중심이고 실물 냉장고는 후속이다.

### 지금까지 확인한 결과

- **전력 채널 두절 경보 (#82, #136, 규약 v1.4)**
  - 전력값이 5분 연속 없거나 최근 30분 중 15분 이상 없으면 `det/alarm`으로 `power_lost` start를 보낸다. 위변조 경보와는 따로 센다. 15분 이상 끊겼으면 복구하고 5분째에 end를 보낸다.
  - 4분 끊고 1분 통과시키기를 반복하면 전에는 울리지 않았지만, 이제 18분째에 울린다. B-09 손실 조건 20가지(시드 30개씩)에서 새 규칙 때문에 추가로 울린 시드는 없었다(#144). 10분마다 4분씩(40%)만 끊으면 여전히 울리지 않는다.
  - 에뮬레이터로 전력 노드를 10·30·60·120분 끊어 보았다. 모두 5분째에 경보가 시작됐다. 이때 위변조 오경보가 없었던 것은 시드 하나의 결과였다. 시드 20개로 다시 재니 30분 두절에서 17번 오경보가 났다(#124). 엔진을 고친 뒤에는 같은 조건에서 0번이다(#125).
  - 탐지기를 켠 뒤 전력이 한 번도 오지 않아도 알리고, 재시작 공백은 두절로 세지 않는다(#87).
- **비열등 한계 (#137, 2026-12-22 확정)**: 손실 조건이 무손실보다 떨어지지 않았다고 보는 기준은 탐지율 차이 5%p 이하(공격마다 시드 60개, 단측 95% 정확 구간)와 평균 탐지 지연 증가 1분 이하(같은 시드끼리 짝지은 부트스트랩 95% 구간의 위 끝)다. 탐지율은 같은 시드의 무손실에서는 탐지했는데 손실 때문에 놓친 회차를 60으로 나눠 상한을 구한다. 새로 잡은 회차로 상쇄하지 않으므로 0회(상한 4.87%)만 통과하고 1회(7.66%)면 통과하지 못한다([근거](https://github.com/Jakpae/blood-fridge-testbed/issues/137#issuecomment-7922409297)). 결과를 본 뒤에는 바꾸지 않는다.
- **채점 방식의 한계 (#137)**: 탐지 지연은 탐지한 회차만의 값이라, 미탐이 많은 조건은 실제보다 좋아 보일 수 있다. 복원 오차는 공격 구간 전체로 잰다(#145). 탐지 지연은 경보의 원인이 된 분까지이고, 늦은 표본을 기다린 시간은 `alert_delay_min`(알림 지연)으로 따로 낸다. 이 정의는 B-06 결과를 본 뒤에 정했다(#172). 30회 중 30회 탐지도 탐지율 90% 이상이라는 뜻일 뿐(단측 95%), "저하 없음"의 증명은 아니다.
- **client ID 도용 (#135)**: `env` 계정이 전력 노드나 수집기의 ID로 접속해 전력 노드의 연결을 끊고 수집기의 대기 표본을 지우는 것을 시험용 브로커에서 재현했다. 지금은 계정마다 ID를 하나로 정해 둘 다 거부한다(#140).
- **실시간 손실과 짧은 지연 (B-00~B-05, B-07, #8)**: MQTT QoS 1로 실제 시간 330분씩 1,285회를 보냈다. 손실 1~20% 또는 지연 50~1,000 ms를 건 공격 837회를 같은 시드의 무손실과 비교했더니 탐지 여부, 탐지 지연, 온도 복원 오차가 모두 같았다([전체 표](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7949900460)).
  - 잃은 패킷은 재전송되어 메시지가 하나도 사라지지 않았다. 늘어난 알림 지연은 평균 0.02분 이하다. 메시지가 끝내 사라지는 경우는 아래 B-09에서 따로 쟀다.
  - 조건·공격마다 시드 30개라 비열등 판정에는 쓰지 않는다(0/30의 단측 95% 상한 9.5%). 조건마다 같은 시드를 쓰므로 837회를 독립 표본으로 세지 않는다.
  - 계획한 1,290회 중 5회는 전송을 마친 뒤 연결을 닫다가 난 오류로 기록이 남지 않았다.
  - 한 PC 안의 가상 망에서 나가는 방향에만 독립 손실을 걸었다. 손실이 몰리거나 왕복 시간이 긴 실제 Wi-Fi는 다를 수 있다. 엔진은 #174로 고치기 전 버전이다.
- **큰 지연에서의 실시간 탐지 (B-06, #8)**: 온도 채널만 늦추고 360회(회차마다 실시간 330분)를 돌렸다. 메시지 유실은 없었다. 저장한 수신 기록을 규약 v1.5와 #172의 기준으로 다시 채점했다. 전송을 다시 한 것은 아니다. `defrost_replay`·`compoff_replay` 합계(시드 30개씩)다.

    | 설정 지연 | 실제 지연 중앙값 | 탐지: 규약 v1.4 | 탐지: 규약 v1.5 | 늘어난 알림 지연 평균 |
    |---|---|---|---|---|
    | 0초 | 0.03초 | 60/60 | 60/60 | 기준 |
    | 5±1초 | 5.0초 | 60/60 | 60/60 | 0.1분 |
    | 20±5초 | 30.0초 | 4/60 | 60/60 | 0.5분 |
    | 35±2초 | 52.3초 | 0/60 | 60/60 | 0.9분 |

  - v1.4까지는 탐지기가 30초 넘은 표본(`late`)을 실시간으로 쓰지 않아, 탐지가 멈추고도 아무 경보가 없었다(#154). v1.5(#157)는 그 분의 표본이 다 오면 바로, 아니면 최대 90초까지 기다린다.
  - v1.5에서는 원인이 된 분까지의 탐지 지연과 복원 오차가 지연 0초일 때와 모든 회차에서 같다. 늦어지는 것은 기다린 만큼의 알림 시각뿐이다.
  - 공격이 없는 회차의 오경보는 0건이지만 시드 30개를 네 지연 조건에 똑같이 쓴 것이라, 회차당 오경보 확률의 단측 95% 상한은 9.5%다. 시작 시각을 고정한 조건의 값이다.
  - 지연을 처음부터 끝까지 걸었고 냉장고 모델은 하나다. 한 분 안의 표본은 모두 같다. 자세한 조건은 [#8 결과](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7922408632)에 있다.
- **온도 채널 두절 경보 (`env_lost`, #154, 규약 v1.5)**: `power_lost`와 같은 규칙(5분 연속 또는 최근 30분 중 15분 이상 없음)을 온도에 적용한다. 손실률 1~20%에서 한 번에 2분 이하로 끊길 때는 시드 60개 모두 한 번도 울리지 않았다. 5분씩 끊기면 손실률 1·5·10·20%에서 60개 중 6·30·45·55개가 울렸다. 울리는 동안에는 비교할 표시 온도가 없어 위변조를 탐지하지 못한다. 회차 중간에 온도를 완전히 끊었을 때(시드 16개) 위변조 경보는 없었고, 끊긴 동안의 실제 온도 복원 오차 중앙값은 0.07 °C(공격 없음)~1.29 °C(`defrost_replay`)였다.
- **메시지가 사라질 때의 탐지 (B-09 재측정, #137)**
  - 조건: 재전송 없이 표본이 완전히 사라지는 오프라인 재생이다. 공격 7종 × 시드 60개, 무작위 시작 시각, 손실 1~20%, 독립 손실과 2·5·15·30분 연속 손실, 온도 채널만 또는 두 채널. 엔진은 #174로 고치기 전 버전이다. GPT가 측정하고 Claude가 원본에서 따로 계산해 같은 판정을 얻었다([전체 표](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7946127131)).

    | 손실 방식 | 비교 수 | 충족 | 악화 | 보류 |
    |---|---|---|---|---|
    | 독립 | 56 | 50 | 0 | 6 |
    | 2분 연속 | 56 | 33 | 3 | 20 |
    | 5분 연속 | 56 | 22 | 10 | 24 |
    | 15분 연속 | 56 | 14 | 19 | 23 |
    | 30분 연속 | 56 | 14 | 22 | 20 |

  - '충족'은 위 비열등 기준 두 가지를 모두 만족한 것, '악화'는 한계를 넘은 것이 확인된 것, '보류'는 시드 60개로 판단할 수 없는 것이다. 다중비교 보정은 하지 않았다.
  - **가설 H2a의 범위**(손실 1·5%, 독립 또는 2분 이하 연속)에서는 56개 중 충족 50, 악화 0, 보류 6이다. 대부분 유지됐지만 가설 전체가 확인된 것은 아니다.
  - 가장 나쁜 조건은 두 채널이 30분씩 20% 끊길 때다. `compoff_replay` 탐지가 60/60에서 53/60으로 떨어지고 평균 16분 늦어졌다.
  - `spike`는 60회 중 7회에서 변조가 한 번도 일어나지 않았다. 무손실 탐지 54회 중 1회도 변조가 없던 회차의 오경보다.
  - 이전 측정(#99, #120)은 시드 30개의 탐색적 결과이고 일부는 고치기 전 엔진(#125 이전)의 값이라 이 표로 대신한다. #103 전의 `interp` 결과와 한 분 안의 표본이 모두 같았던 #68의 결과도 근거로 쓰지 않는다.
- **정상 운전의 오경보 (#173)**
  - 무작위 시작 시각의 정상 운전에서 공격도 손실도 없는데 위변조 경보가 났다. B-09 무손실 13.75일에 5건, 하루 0.36건(단측 95% 상한 0.76)이다. 시작 시각을 고정한 이전 실험의 "오경보 0건"을 일반적인 오경보율로 쓰면 안 된다.
  - 주된 원인은 막 시작된 제상을 압축기 기동으로 읽은 것이다. 고친 엔진(#174)은 새 시드의 정상 운전 60일에서 11건이 3건으로 줄었다. 하루 0.05건(상한 0.13)이다. 정상 운전을 1,000일로 늘려 배치 계산으로 다시 재니 하루 0.097건(상한 0.115)이었다([기록](https://github.com/Jakpae/blood-fridge-testbed/issues/173#issuecomment-7950715994)). 앞으로는 이 값을 쓴다. 이 상한은 경보가 서로 독립이라고 본 값인데 `virtual` 경보는 한 회차에 몰려 나므로, 실제 불확실성은 더 크다. 공격 7종 × 시드 60개에서 새로 놓친 회차는 없었고, `spike`와 `drift`의 평균 탐지 지연은 약 0.6분 늘었다.
  - 가상 냉장고 한 대의 값이다. B-09와 실시간 실험은 고치기 전 엔진으로 채점했으므로 새 엔진의 값과 섞지 않는다.
- **공격 차단 반복 실험 (EXP-A, #163)**: 테스트용 Mosquitto(127.0.0.1)를 거쳐 수집기와 같은 검증 함수에 거부해야 할 메시지 12종(공격 10종, 시계가 틀어진 노드 2종)을 100회씩 무작위 순서로 보냈다. 12종 모두 100/100이 기대한 판정(`malformed`·`auth_fail`·`id_mismatch`·`unknown_node`·`replay`·`stale`·`future`)으로 막혔다. 사이사이 보낸 정상 표본 2,207건은 모두 통과했고, 대조로 순서대로 보낸 60~120초 늦은 정상 표본 100건은 막지 않고 모두 `late`로 받았다. 검증 함수에는 무작위 요인이 없으므로, 이 결과는 시험한 경로가 매번 같은 판정을 냈다는 뜻이지 모든 공격에 대한 차단율이 아니다. 순서가 뒤바뀐 늦은 표본, 중간자 변조(A-09), 브로커 ACL에서의 차단, TLS 경로, 수집기 재시작은 이 실험에 넣지 않았다.
- **보안 전송 비용 (EXP-C, #171)**: M1 맥북의 Docker 안 루프백 브로커에서 QoS 1로 1건씩, 시드 3개마다 모드별 1,000건 × 30회차와 재연결 50회를 쟀다([전체 표](https://github.com/Jakpae/blood-fridge-testbed/issues/8#issuecomment-7937126549)). 같은 회차끼리 뺀 차이이고, 괄호는 시드 3개의 범위다.

    | 모드 | 페이로드 | 전송 지연 중앙값 | 평문보다 늘어난 전송 지연 | 평문보다 늘어난 새 연결 시간 |
    |---|---|---|---|---|
    | 평문 | 111 B | 0.12 ms | – | – |
    | 서명 | 216 B | 0.14~0.15 ms | 0.023~0.031 ms | 차이 없음 |
    | TLS | 111 B | 0.13 ms | 0.004~0.009 ms | 1.22~1.26 ms |
    | 서명+TLS | 216 B | 0.14~0.15 ms | 0.022~0.027 ms | 1.20~1.26 ms |

  - 서명으로 늘어난 105 B 중 84 B가 봉투와 태그이고, 나머지는 본문의 따옴표를 이스케이프한 것이다.
  - ESP32의 연산·전력, 무선망, TLS 레코드 크기는 재지 않았다. 첫 측정(#162)은 다른 PC의 값이라 쓰지 않는다.
- **TLS 게이트웨이를 상대로 한 공격 시험 (#8)**: 8883만 여는 게이트웨이를 Docker로 띄우고, 가상 냉장고 2대를 실시간으로 2분 돌리면서 공격 340건을 보냈다. 260건은 브로커 권한에서, 노드 계정을 빼앗긴 상황을 가정한 80건은 수집기 검증에서 모두 막혔다. 정상 표본 48건은 모두 저장됐다. 한 PC 안의 짧은 시험이며 실제 ESP32와 Wi-Fi는 포함하지 않는다.
- **알림 유실 방지 (#75)**: 알림기는 경보를 보내기 전에 디스크 대기열에 먼저 적고, 실패한 채널만 간격을 늘려 가며 다시 보낸다. 전송 도중 종료했다가 재시작해도 다시 보내는 것을 시험으로 확인했다(#76). 5분이 넘은 경보는 `[지연 전송]`으로 표시하고 24시간이 넘으면 버린다. 전송 직후 종료되면 같은 알림이 한 번 더 갈 수 있다. 대기열(200건)이 가득 차면 요약과 중간 반복부터 버리고 냉장고·`module`별 첫 경보는 남긴다. 20시간 장애를 흉내 낸 시험에서 첫 경보가 모두 남았다(#113).
- **경보 반복 여부 (Duet 지적 11번)**: 공격 8종과 정상 운전을 시드 2개씩 1,680분 돌렸다. 지속형 공격 6종은 경보가 한 번만 시작됐고, `missing`과 정상 운전은 0번이었다. `spike`만 7번·2번 시작됐고, 그중 2번은 앞 경보가 끝난 뒤 10분 안에 다시 시작됐다. 그래서 탐지 엔진은 그대로 두고, 반복 알림은 알림기에서 묶는다. 같은 냉장고·`module`의 경보가 10분 안에 다시 오면 첫 경보만 바로 보내고, 나머지는 창이 끝날 때 요약 한 건으로 보낸다. 묶는 중에 재시작하거나 전송에 실패해도 요약이 사라지지 않는 것을 확인했다(#97).
- **TLS 전용 운영 (#72)**: `compose.tls.yaml`을 겹쳐 쓰면 브로커가 1883을 내부에서도 열지 않는다. 내부·외부 1883 접속 거부, 8883 ACL, 적재를 LIVE 시험으로 확인했다(#77). 펌웨어 기본 빌드는 `tls`이고, 평문은 EXP-C 비교용 `esp32` env로만 남겼다.
- **평문 포트 분리 (#108)**: 기본 설정에서 1883은 게이트웨이 PC 안(`127.0.0.1`)에서만 열린다. 격리망에 평문을 여는 `compose.plain.yaml`은 EXP-C 비교 실험에만 쓴다(#114). Docker Engine 28.0.0보다 낮은 버전은 같은 망의 다른 장비가 로컬 전용 포트에 접근할 수 있다([Docker 문서](https://docs.docker.com/engine/network/port-publishing/)). 이 경우 버전을 올리거나 `compose.tls.yaml`을 쓴다.
- **InfluxDB 토큰 분리 (#74)**: 관리자 토큰은 초기화에만 쓴다. collector는 `tele`·`gt` 쓰기 전용, `export`·`evaluate`는 읽기 전용 토큰(`gateway/influx-secrets/read/.env`)을 쓴다. 조회 토큰으로 쓰기, 수집기 토큰으로 조회가 모두 거부되는 것을 확인했다(#85).
- **탐지기 재시작 (#69)**: 엔진 상태를 1분마다 저장했다가 이어 쓴다. 공격 직전이나 경보 중에 재시작해도 끊김 없이 처리한 결과와 `det/est`·`det/alarm`이 소수점까지 같았다. 이어 쓰지 않으면 재시작 뒤 30분 동안 공격이 진행 중이어도 경보가 없었다(대조 시험). 공백이 30분을 넘거나, 상태 파일이 깨졌거나, 다른 아티팩트이면 예열부터 다시 한다(#70, `detection/tests/test_resume.py`).
- **늦게 도착한 표본 `late` (규약 v1.2, #27)**: 게이트웨이와 탐지기의 판정이 같은 사례 10건(30초·1시간 경계, `det/*`는 30초, `replay` 우선)에서 일치했다(CI, `detection/tests/test_late.py`, 건너뜀 0건). 게이트웨이는 `late`를 재시작 후에도 `replay`로 막고, InfluxDB에 `late=true`로 저장한다(#63). 실시간 탐지기는 `late`를 모델에 넣지 않고, `export` → `replay`로 결측 구간을 사후 복원한다(#64).
- **네트워크 공격 차단 (#32)**: 조작 공격 6종(`no_signature`·`forged_signature`→`auth_fail`, `unknown_node`, `id_spoof`→`id_mismatch`, `replay`·`boot_rewind`→`replay`, `stale_replay`→`stale`)이 게이트웨이 `verify()`에서 모두 기대한 verdict로 막혔다. `localhost`·`10.42.0.0/24` 밖 대상과 물리·기본 인터페이스는 도구가 거부한다. `tc netem` 손상 주입은 적용 후 원래 qdisc로 되돌린다(#66). 이후 `no_tag`·`bad_json`→`malformed`, `non_ascii_tag`→`auth_fail`을 추가했다. 시계가 틀어진 정상 노드를 흉내 내는 `--clock-skew`(시험용 키 필요)는 `future`·`stale`로 막힌다(#92). `--tls --cafile`로 TLS 브로커에도 주입할 수 있고, 다른 CA의 인증서면 접속을 거부한다(#106, CI의 Mosquitto로 확인).
- **에뮬레이터 → 게이트웨이 검증**: 에뮬레이터 메시지 54,000건이 게이트웨이 검증을 모두 통과했다. 같은 메시지를 다시 보내면 `replay`로 차단된다.
- **실시간 탐지 = 원본 시뮬레이션**: 공격 5종의 첫 경보 시각이 원본 배치 탐지와 같았다. 원신호는 "그 시점까지의 데이터만 넣은 배치"와 소수점까지 같았다. #174부터는 제상이 시작된 직후 4분이 예외다.
- **복원 오차**:

  | 공격 | 보고 온도 오차 | 복원 온도 오차 |
  |---|---|---|
  | offset | 1.50 °C | 0.07 °C |
  | defrost_replay | 16.87 °C | 1.04 °C |
  | compoff_replay | 8.22 °C | 0.73 °C |

- **종단 간 동작**: 에뮬레이터 → Mosquitto → 탐지기를 각각 따로 실행해서 연결했고, 공격을 넣으면 경보가 발생했다. 탐지 엔진의 1분 처리 시간은 약 7 ms다(Ryzen 5 7500F, 중앙값). #176에서 판정 결과를 바꾸지 않고 36.5 ms에서 줄였다.
- **펌웨어 빌드 (CI, #53)**: 7개 빌드 환경(env-node: esp32, tls, demo / power-node: esp32, tls, sht31, sht31-tls)이 모두 빌드되고, 호스트 테스트(HMAC 벡터, UTC 10초 구간, FIFO, SHT31)가 통과한다. SHT31 실물 동작은 부품 도착 후 확인한다. #77·#83은 연달아 merge하면서 `main`의 펌웨어 검사가 취소됐었는데, 합쳐진 상태로도 7개 환경이 모두 빌드되는 것을 확인했다(#107).
- **게이트웨이 (Docker)**: 서비스 4개 기동, TLS, ACL, 냉장고 2대 수집, chrony 응답을 모두 확인했다 (#13). 2026-12-21에 Windows의 Docker Desktop에서 다시 확인했다. NTP 포트를 11123으로 바꿔야 켜지며, 이 설정으로 시험 71개가 통과했다 (#130). 2026-12-22에 인증서 분리와 client ID 고정이 들어간 구성을 다시 띄워 시험 74개가 통과했고, 인증서 갱신과 CA 키 이전 절차도 문서대로 동작했다([기록](https://github.com/Jakpae/blood-fridge-testbed/pull/143#issuecomment-7921867070)).
- **전체 구성 (게이트웨이 + 에뮬레이터 + 탐지기)**: 실제 계정·ACL·TLS(8883)로 냉장고 2대를 1초에 2분 속도로 돌렸다.
  - 탐지기 수신 3,948건이 모두 검증을 통과했고, 공격 직후 경보가 발생했다(원인 `T+P`).
  - InfluxDB에는 측정값과 탐지 결과가 모두 저장됐다.
- **알려진 한계**
  - 에뮬레이터를 최대 속도(`--speed 0`)로 게이트웨이를 거쳐 돌리면, 탐지기 대기열 한도(기본 1,000건)를 넘어 메시지가 버려진다. 게이트웨이를 거칠 때는 `--speed 300` 이하를 쓴다(`emulator/README.md`).
  - GitHub CI에서만 통합 테스트가 `ConnectionRefused`로 실패했었다. Ubuntu의 mosquitto AppArmor 프로필이 tmp 경로의 설정 파일을 막았기 때문이고, #26에서 고쳤다. 이제 CI에서 실제 mosquitto 통합 테스트까지 모두 통과한다. 브로커가 뜨지 않으면 테스트가 브로커 로그를 함께 보여 준다(`emulator/testing.py`).

## 빠른 시작 (하드웨어 없이)

Windows PowerShell 기준이고, 저장소 루트에서 실행한다. 두 가지 경로가 있다.

### 공통 준비 (한 번만)

```powershell
py -3.12 -m venv .venv; .venv\Scripts\Activate.ps1
pip install -r detection/requirements.txt      # emulator와 같은 의존성
python -m detection calibrate --sim 0 --quick --out detection/artifacts/fr01.joblib   # 탐지 모델 학습 (약 20초)
```

새 PowerShell 창을 열 때마다 `.venv\Scripts\Activate.ps1`을 먼저 실행한다.

### 경로 1: 로컬 Mosquitto만 (가장 빠름)

게이트웨이 없이 에뮬레이터 → 브로커 → 탐지기만 확인한다. 이 경로에서만 익명 접속을 허용한다. Mosquitto 2.x가 필요하다.

```powershell
# 노드 키 생성 (루트 .env, 이 경로 전용)
python -m emulator keygen --with-det --out .env

# 창 0: 로컬 브로커 (127.0.0.1에서만 익명 허용)
"listener 1883 127.0.0.1`nallow_anonymous true" | Set-Content -Encoding ascii $env:TEMP\bft-local.conf
& "C:\Program Files\mosquitto\mosquitto.exe" -c $env:TEMP\bft-local.conf -v

# 창 1: 탐지기
python -m detection run --artifact detection/artifacts/fr01.joblib --keys-file .env --clock message

# 창 2: 가상 냉장고. 300분째부터 표시 온도를 1.5 °C 낮게 조작
python -m emulator --keys-file .env --speed 0 --duration-min 400 --attack offset --at 300
```

창 1에 `경보 start: ... 원인=T`가 찍히면 성공이다.

### 경로 2: 게이트웨이 경유 (수집·저장·대시보드까지)

게이트웨이 브로커는 익명 접속을 받지 않는다(`allow_anonymous false`). 키와 MQTT 계정은 `gateway/.env` 하나로 같이 쓴다. 자세한 내용은 [`gateway/README.md`](gateway/README.md)에 있다.

```powershell
# 게이트웨이 최초 설정과 기동 (Docker Compose v2 필요)
cd gateway
python -m pip install -r requirements.txt
python tools/init_env.py                      # gateway/.env 생성 (기존 파일은 덮어쓰지 않음)
# Windows에서는 gateway/.env의 NTP_PORT=123을 NTP_PORT=11123으로 바꾼다 (Windows 시간 서비스와 충돌, 에뮬레이터 시험 전용)
# 가속 재생을 하려면 gateway/.env의 CLOCK=wall을 CLOCK=message로 바꾼다 (시각 검사만 생략)
docker compose up --build -d
cd ..

# 창 1: 탐지기 (게이트웨이 계정과 키 사용)
python -m detection run --artifact detection/artifacts/fr01.joblib --keys-file gateway/.env --auth-file gateway/.env --clock message

# 창 2: 가상 냉장고. 게이트웨이를 거칠 때는 --speed 300 이하 (emulator/README.md)
python -m emulator --keys-file gateway/.env --auth-file gateway/.env --speed 120 --duration-min 400 --attack offset --at 300
```

실시간 재생(`--speed 1`)을 할 때는 `CLOCK=wall` 그대로 두고, 탐지기의 `--clock message`도 뺀다. 대시보드(Grafana, 알림)까지 보려면 [`dashboard/README.md`](dashboard/README.md)를 따라 읽기 전용 토큰을 만들고, 대시보드 MQTT 계정 비밀번호 `MQTT_DASHBOARD`를 `gateway/.env`와 `dashboard/.env`에 같은 값으로 넣은 뒤 `dashboard/`에서 `docker compose up --build -d`를 실행한다. 자세한 옵션은 각 폴더의 README를 본다.

## 공격 시나리오

에뮬레이터의 `--attack`과 탐지 평가에 쓰는 공격이다. 원본 정의는 [`simulation/attacks.py`](simulation/attacks.py)에 있다.

| 이름 | 내용 | 조작 대상 | 실물 재현 조건 |
|---|---|---|---|
| `offset` | 온도 값을 1.5 °C 낮게 조작 | T | 센서 값 위조만 |
| `spike` | 온도 값을 순간적으로 튀게 조작 | T | 센서 값 위조만 |
| `drift` | 온도 값을 서서히 낮게 조작 | T | 센서 값 위조만 |
| `multi` | 온도·압력 값을 함께 낮게 조작 | T, P | 센서 값 위조만 |
| `defrost_freeze` | 제상 히터 강제 가동 + 표시 숫자 멈추기 | T, P + 히터 | 제상 히터가 있는 냉장고 |
| `defrost_replay` | 제상 히터 강제 가동 + 어제 기록 재생 | T, P + 히터 | 제상 히터가 있는 냉장고 |
| `compoff_replay` | 압축기 끄기 + 어제 기록 재생 | T, P + 압축기 | 압축기 릴레이 |
| `missing` | 온도 기록 끊김 (30~120분, 에뮬레이터 기본 60분) | 없음 (결측) | 없음 |

## 테스트

하드웨어 없이 모두 돌릴 수 있다. 폴더마다 `requirements.txt`와 `tests/`가 있다.

```powershell
pip install -r detection/requirements.txt -r gateway/requirements.txt -r dashboard/requirements.txt -r network/experiments/requirements.txt pytest
python -m pytest emulator/tests -q            # 에뮬레이터
python -m pytest detection/tests -q           # 탐지 엔진 (종단 간 테스트 포함 약 4분)
python -m pytest gateway/tests -q             # 게이트웨이 (Docker가 필요한 시험은 LIVE=1일 때만)
python -m pytest dashboard/tests -q           # 대시보드 알림·메트릭
python -m pytest network/tests network/experiments/tests -q   # 네트워크 측정·실험 실행기
pio run -d firmware/power-node; pio run -d firmware/env-node   # 펌웨어 빌드 (src/secrets.example.h를 secrets.h로 복사한 뒤)
```

- 실제 브로커를 쓰는 통합 테스트는 mosquitto가 있어야 돈다. `MOSQUITTO_BIN`이나 PATH에서 찾고, 없으면 건너뛴다.
- CI(`.github/workflows/ci.yml`)는 PR마다 다음을 실행한다. 바뀐 폴더와 관련된 시험만 돌고, merge한 뒤 `main`에서는 전부 돈다. 자세한 내용은 [`.github/CI.md`](.github/CI.md)에 있다.
  - 폴더별 pytest(mosquitto 통합 테스트 포함), compose 설정 검사
  - 펌웨어: `platformio.ini`의 모든 빌드 환경(`[env:*]`) 빌드와 호스트 테스트(HMAC 벡터, 10초 구간, FIFO, SHT31)
  - 비밀정보 검사(gitleaks, PR 커밋 범위)
  - AGENTS.md 규칙 검사(담당 폴더, 규약 파일 변경 라벨)

## 문서 안내

| 문서 | 내용 |
|---|---|
| [`docs/interfaces.md`](docs/interfaces.md) | 인터페이스 규약 v1.4: 토픽, 메시지 형식, 단위, 서명·검증 순서, 기본 설정 |
| [`docs/research/literature.md`](docs/research/literature.md) | 선행연구 25편과 2026년 냉장설비 공격 사례(출처 구분) |
| [`docs/research/threat-model.md`](docs/research/threat-model.md) | 보호 자산, 신뢰 구역, 공격자 계층, 공격 표면과 방어 매핑 |
| [`docs/research/experiment-design.md`](docs/research/experiment-design.md) | 연구 질문, 실험 조건, 지표, 사람 결정 항목(D1~D8) |
| [`docs/research/paper-outline.md`](docs/research/paper-outline.md) | 논문 목차 |
| [`docs/research/paper-draft.md`](docs/research/paper-draft.md) | 논문 초안 1~2장 (서론, 관련 연구) |
| [`hardware/README.md`](hardware/README.md) | BOM, 핀맵, 배선도, 안전 수칙, 데이터시트 목록 |
| [`hardware/bringup.md`](hardware/bringup.md) | 실물 노드 점검과 정상 운전 데이터 수집 절차 |
| [`docs/agent-assignments.md`](docs/agent-assignments.md) | 에이전트별 이슈 배정과 교차 리뷰 규칙 |


## 폴더 구조

| 폴더 | 내용 | 문서 |
|---|---|---|
| `simulation/` | 아이디어톤 시뮬레이션 코드 원본 (기준선, 수정하지 않음) | [README](simulation/README.md) |
| `emulator/` | 가상 노드: 하드웨어 없이 규약대로 데이터를 발행한다 | [README](emulator/README.md) |
| `detection/` | 실시간 탐지 엔진(simulation에서 포팅), 평가·내보내기 도구 | [README](detection/README.md) |
| `gateway/` | MQTT 브로커, 수집기, InfluxDB, NTP (`docker compose`) | [README](gateway/README.md) |
| `firmware/` | ESP32 펌웨어 (전력 노드, 환경 노드, PlatformIO) | [README](firmware/README.md) |
| `network/` | 성능 측정, 실험 실행기, 공격·손상 주입 (Claude) | [README](network/README.md), [실행기](network/experiments/README.md) |
| `dashboard/` | 대시보드(Grafana)와 경보 알림(텔레그램·메일) | [README](dashboard/README.md) |
| `hardware/` | BOM, 핀맵, 배선도, 안전 수칙, 데이터시트 | [README](hardware/README.md) |
| `data/` | 실측 데이터 (원본은 git에 올리지 않음) | |
| `docs/` | 인터페이스 규약, 에이전트 배정, 연구 문서(`research/`), 그림(`figures/`) | [interfaces.md](docs/interfaces.md), [research](docs/research/README.md), [figures](docs/figures/README.md) |

## 하드웨어 준비 (사람이 할 일)

- 부품과 예산은 [`hardware/BOM.md`](hardware/BOM.md)에 있다. 최소 구성은 약 44만 원, 권장 구성은 약 72만~90만 원이다. AC 라인 분리기(기본안, #86) 값은 국내가를 확인하지 못해 빠져 있다.
- **냉장고 선택 기준**
  - **컴프레서식이어야 한다.** 펠티어식은 쓸 수 없다. 와인셀러는 펠티어식이 많으니 반드시 확인한다.
  - **정속형(비인버터)이 좋다.** 인버터식은 탐지 모델을 확장해야 한다.
  - **제상 히터가 있으면** 공격 7종을 모두 재현할 수 있다. 직냉식은 5종과 결측만 가능하다.
- AC 220V 배선 전에 [`hardware/safety.md`](hardware/safety.md)의 체크리스트를 확인한다.

## 협업 방식 (AI 에이전트)

- 공통 규칙: [`AGENTS.md`](AGENTS.md). 이슈 하나에 브랜치 하나, PR 하나로 작업하고, 담당 폴더만 수정한다.
- 인터페이스 규약 (모든 구성요소의 기준): [`docs/interfaces.md`](docs/interfaces.md)
- 에이전트별 배정: [`docs/agent-assignments.md`](docs/agent-assignments.md)
- CI와 브랜치 보호: [`.github/CI.md`](.github/CI.md)

## 안전 원칙

- 실제 혈액 보관 장비에는 연결하지 않는다. 실험용 냉장고만 사용한다.
- 공격 실험은 연구실 **격리망**에서만 수행한다.
