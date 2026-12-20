# Blood Fridge Testbed

혈액 냉장고 센서 위변조 탐지를 **실물 테스트베드**로 구현하고, **네트워크 관점(정보통신공학)**으로 확장하는 연구 저장소입니다.

> 출발점: [Jakpae/Blood-fridge-tamper-detection](https://github.com/Jakpae/Blood-fridge-tamper-detection) (2026 ADSA+ 아이디어톤 제출본, 커밋 `e82e665`, 태그 `v1.0-ideathon`)
> 핵심 아이디어: 공격자가 온도 센서 값을 조작해도, 분리된 채널로 계측한 **전력**으로 실제 온도를 역산해 위변조를 탐지하고 복원한다.

## 목표

1. **실물 구현**: 소형 냉장고, ESP32, 전력 계측 모듈로 테스트베드를 만들고 열모델 계수를 실측으로 보정한다
2. **실시간 파이프라인**: 센서 노드 → 게이트웨이 → 실시간 탐지 → 대시보드
3. **네트워크 연구**: 이종 채널 분리, OT 프로토콜 공격·방어, 보안 전송 오버헤드, 통신 품질과 탐지 성능의 관계

## 시스템 구성

```
 [실험용 냉장고]
   ├─ AC 전원 ─ CT ─ 전력 노드 pwr (ESP32): W, V, I, PF, Wh, Ta ──── 계측 채널 (신뢰) ──┐
   └─ 내부 ──────── 환경 노드 env (ESP32): T (표시 온도, 공격 대상), Te ── 제어망 ───────┤
                                                                                        ▼
 ┌─ 게이트웨이 (gateway/, docker compose)
 │    Mosquitto (1883/8883, 계정·ACL) ──▶ 수집기 (서명·재전송·신선도 검증) ──▶ InfluxDB (tele, gt)
 │         │   ▲                                       └──▶ verdict DB (SQLite)
 │    chrony (격리망 시간 서버)
 └─────────┼───┼──────────────────────────────────
           │   │
 pwr·env 구독   det/est, det/alarm 발행 (서명) → 수집기가 검증해 InfluxDB에 저장
           ▼   │
 ┌─ 탐지 엔진 (detection/, 별도 실행): 1분 집계 → 열모델 → CUSUM → 경보·복원 온도

 ┌─ 대시보드 (dashboard/, 별도 compose): InfluxDB 읽기 + status·det/alarm 구독 → Grafana, 텔레그램·메일

 하드웨어가 없을 때는 emulator/가 pwr, env 노드를 대신한다 (simulation 물리 모델 + 공격 주입).
```

- 게이트웨이 compose의 서비스는 `broker`, `collector`, `influx`, `chrony`다(#22에서 bucket 초기화 `buckets` 추가). 탐지 엔진과 대시보드는 따로 실행한다.
- 측정값(`tele`)과 탐지 결과(`det/est`, `det/alarm`)는 노드별 HMAC-SHA256으로 서명한다. 온라인 상태(`status`, 접속이 끊길 때의 LWT 포함)는 서명하지 않는 참고용이다.
- 수신 측은 서명, 재전송(`boot`·`seq`), 신선도를 검사한다.
- 자세한 형식은 [`docs/interfaces.md`](docs/interfaces.md) (v1.1)에 있다.

## 진행 현황

> 마지막 갱신: 2026-12-20. 큰 작업이 merge될 때마다 이 표를 갱신한다.

| 단계 | 이슈 | 작업 | 담당 | 상태 |
|---|---|---|---|---|
| M0 | #1 | 인터페이스 규약 v1 → v1.1 (`ts` 기준 명확화) | Claude + 사람 | ✅ 완료 |
| M1 | #2 | 하드웨어 설계 문서 (BOM, 핀맵, 배선도, 안전 수칙) | Gemini | ✅ 완료 (#16) |
| M1 | #5 | 게이트웨이 (Mosquitto, 수집기, InfluxDB, chrony) | GPT | ✅ 완료 (#13) |
| M1 | #10 | CI (폴더별 테스트, 펌웨어 빌드, 비밀정보 검사, 규칙 검사) | Claude | ✅ 완료 (#18) |
| M1 | #3 | 가상 노드 에뮬레이터 | Claude | 🔄 리뷰 중 (#14) |
| M1 | #4 | ESP32 펌웨어 | GPT | ⏳ 대기 |
| M1 | #9 | 연구 문서 (선행연구, 실험 설계, 위협 모델) | Gemini | ⏳ 대기 |
| M2 | #6 | 실시간 탐지 엔진 | Claude | 🔄 리뷰 중 (#17) |
| M2 | #19 | 게이트웨이 후속 (gt 저장소 분리, DB 쓰기 실패 처리) | GPT | ⏳ 대기 |
| M2 | #7 | 대시보드와 알림 | Gemini | ⏳ #13, #17 이후 |
| M3 | #8 | 네트워크 실험 도구 | GPT | ⏳ #14, #17 이후 |

### 지금까지 확인한 결과

- **에뮬레이터 → 게이트웨이 검증**: 에뮬레이터 메시지 54,000건이 게이트웨이 검증을 모두 통과했다. 같은 메시지를 다시 보내면 `replay`로 차단된다.
- **실시간 탐지 = 원본 시뮬레이션**: 공격 5종의 첫 경보 시각이 원본 배치 탐지와 같았다. 원신호는 "그 시점까지의 데이터만 넣은 배치"와 소수점까지 같았다.
- **복원 오차**:

  | 공격 | 보고 온도 오차 | 복원 온도 오차 |
  |---|---|---|
  | offset | 1.50 °C | 0.07 °C |
  | defrost_replay | 16.87 °C | 1.04 °C |
  | compoff_replay | 8.22 °C | 0.73 °C |

- **종단 간 동작**: 에뮬레이터 → Mosquitto → 탐지기를 각각 따로 실행해서 연결했고, 공격을 넣으면 경보가 발생했다. 1분 처리 시간은 약 45 ms다.
- **게이트웨이 (Docker)**: 서비스 4개 기동, TLS, ACL, 냉장고 2대 수집, chrony 응답을 모두 확인했다 (#13).
- **전체 구성 (게이트웨이 + 에뮬레이터 + 탐지기)**: 실제 계정·ACL·TLS(8883)로 냉장고 2대를 1초에 2분 속도로 돌렸다.
  - 탐지기 수신 3,948건이 모두 검증을 통과했고, 공격 직후 경보가 발생했다(원인 `T+P`).
  - InfluxDB에는 측정값과 탐지 결과가 모두 저장됐다.
- **알려진 한계**: 에뮬레이터를 최대 속도로 돌리면 Mosquitto 대기열 한도(기본 1,000건)를 넘어서 메시지가 버려진다. #19에서 설정을 조정한다.

## 빠른 시작 (하드웨어 없이)

Windows PowerShell 기준이고, 저장소 루트에서 실행한다. 에뮬레이터와 탐지 엔진은 #14와 #17이 merge된 뒤에 `main`에서 쓸 수 있다. 두 가지 경로가 있다.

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
# 가속 재생을 하려면 gateway/.env의 CLOCK=wall을 CLOCK=message로 바꾼다 (시각 검사만 생략)
docker compose up --build -d
cd ..

# 창 1: 탐지기 (게이트웨이 계정과 키 사용)
python -m detection run --artifact detection/artifacts/fr01.joblib --keys-file gateway/.env --auth-file gateway/.env --clock message

# 창 2: 가상 냉장고. 게이트웨이를 거칠 때는 --speed 300 이하 (emulator/README.md)
python -m emulator --keys-file gateway/.env --auth-file gateway/.env --speed 120 --duration-min 400 --attack offset --at 300
```

실시간 재생(`--speed 1`)을 할 때는 `CLOCK=wall` 그대로 두고, 탐지기의 `--clock message`도 뺀다. 자세한 옵션은 각 폴더의 README를 본다.

## 폴더 구조

| 폴더 | 내용 | 문서 |
|---|---|---|
| `simulation/` | 아이디어톤 시뮬레이션 코드 원본 (기준선, 수정하지 않음) | [README](simulation/README.md) |
| `emulator/` | 가상 노드: 하드웨어 없이 규약대로 데이터를 발행한다 | #14 |
| `detection/` | 실시간 탐지 엔진 (simulation에서 포팅) | #17 |
| `gateway/` | MQTT 브로커, 수집기, InfluxDB, NTP (`docker compose`) | [README](gateway/README.md) |
| `firmware/` | ESP32 펌웨어 (전력 노드, 환경 노드) | #4 |
| `network/` | 공격·방어·성능 측정 실험 | #8 |
| `dashboard/` | 대시보드와 알림 | #7 |
| `hardware/` | BOM, 핀맵, 배선도, 안전 수칙, 데이터시트 | [README](hardware/README.md) |
| `data/` | 실측 데이터 (원본은 git에 올리지 않음) | |
| `docs/` | 인터페이스 규약, 에이전트 배정, 연구 문서(`research/`) | [interfaces.md](docs/interfaces.md) |

## 하드웨어 준비 (사람이 할 일)

- 부품과 예산은 [`hardware/BOM.md`](hardware/BOM.md)에 있다. 최소 구성은 약 44만 원, 권장 구성은 약 72만~90만 원이다.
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
