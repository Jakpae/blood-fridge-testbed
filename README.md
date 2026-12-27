<div align="center">

# 🩸 Blood Fridge Testbed

### 혈액 냉장고 온도 위변조 실시간 탐지·복원 시스템

[![CI](https://github.com/Jakpae/blood-fridge-testbed/actions/workflows/ci.yml/badge.svg)](https://github.com/Jakpae/blood-fridge-testbed/actions/workflows/ci.yml)
![프로젝트 시작](https://img.shields.io/badge/프로젝트_시작-2026.12.20-green?style=flat)
![현재 단계](https://img.shields.io/badge/현재_단계-에뮬레이터_검증-yellow?style=flat)

[빠른 시작](#-빠른-시작) · [실험 결과](docs/results.md) · [진행 현황](docs/progress.md) · [메시지 규약](docs/interfaces.md)

<picture>
  <source media="(max-width: 600px)" srcset="docs/figures/system-overview-mobile-en.svg">
  <img src="docs/figures/system-overview-en.svg" width="100%" alt="프로젝트 개요: 공격자가 바꿀 수 있는 표시 온도를 전력으로 추정한 온도와 비교해 위변조를 찾는다. 센서 노드의 측정값은 MQTT 브로커를 거쳐 실시간 탐지, 수집기·저장소, 대시보드·알림으로 간다">
</picture>

<sub>지금은 실물 센서 노드 대신 에뮬레이터가 보내는 값으로 검증한다.</sub>

</div>

## 📝 소개

혈액 냉장고의 **표시 온도가 조작돼도**, 분리된 채널로 잰 **전력**으로 실제 온도를 역산해 위변조를 탐지하고 복원한다.

- **문제:** 공격자가 온도 센서 값을 위조하면, 온도만 보는 감시는 속는다.
- **방법:** 전력과 열모델로 실제 온도를 추정해 보고값과 비교한다.
- **흐름:** 센서 노드 → 게이트웨이(MQTT·InfluxDB) → 실시간 탐지 → Grafana·알림
- **네트워크 연구:** 채널 분리, OT 프로토콜 공격·방어, 보안 전송 비용, 통신 품질과 탐지 성능의 관계

> **현재 단계: 에뮬레이터·시뮬레이션 검증.** 실물 냉장고와 ESP32 실측은 아직 하지 않았다.

출발점은 [Blood-fridge-tamper-detection](https://github.com/Jakpae/Blood-fridge-tamper-detection)(2026 ADSA+ 아이디어톤 제출본, 태그 `v1.0-ideathon`)이다.

### 화면 구성

<img src="docs/figures/dashboard.png" width="100%" alt="Grafana 대시보드: 표시 온도를 1.5도 낮게 조작한 공격에서 표시 온도와 복원 온도가 갈라지고, 위변조 경보가 빨간색으로 켜져 있다. 아래에는 전력과 외기 온도, 경보 목록이 나온다">

에뮬레이터로 표시 온도를 1.5 °C 낮게 조작한 공격(`offset`)을 재생한 화면이다. 빨간 선이 표시 온도, 파란 점선이 전력으로 복원한 온도다. 경보가 울리면 텔레그램이나 이메일로 알릴 수 있다.

## 📊 핵심 결과

아래 값은 모두 **가상 냉장고**의 시뮬레이션 결과이고, 학습과 평가가 같은 시뮬레이션에서 나왔다. 따로 적지 않으면 냉장고 1대의 값이다.

### 표시 온도는 그대로인데 냉장고는 따뜻해질 때

<img src="docs/figures/attack-example-en.png" width="100%" alt="냉각을 끄고 어제 온도 기록을 틀어 준 공격: 표시 온도는 4도 근처에 머물지만 실제 온도는 4시간 동안 약 13도까지 오른다. 전력으로 추정한 복원 온도는 실제 온도를 따라가고, 공격 2분 뒤 경보가 울린다">

공격자가 냉각을 끄고 어제 온도 기록을 틀어 주면(`compoff_replay`) 표시 온도는 4 °C 근처에 머문다. 하지만 소비 전력이 달라지므로 경보가 울리고, 전력으로 추정한 온도는 실제 온도를 따라간다. 모의실험 한 번의 예이며, 여러 번 시험한 결과는 아래 표에 있다.

### 여러 번 시험한 결과

| 항목 | 결과 | 조건 |
|---|---|---|
| 공격 탐지 | **415/420** | 공격 7종 × 60회, 통신 손실 없음. 놓친 5회는 변조가 일어나지 않은 `spike` |
| 평균 탐지 지연 | **9.9분** | 위와 같음 |
| 정상 운전 오경보 | **하루 0.020건** | 정상 1,000일, #183 엔진 (#190 이후 다시 재지 않음) |
| 냉장고 8대 공격 탐지 | **1,656/1,680** | 성질이 다른 8대 × 공격 7종 × 같은 시드 30개, 통신 손실 없음, #190 엔진. 놓친 24회는 변조가 일어나지 않은 `spike` |
| 냉장고 8대 정상 운전 오경보 | **하루 0.006건** | 냉장고마다 120일, 모두 960일에 6건. #190 엔진 |

| 공격 | 보고 온도 오차 | 복원 온도 오차 |
|---|---|---|
| `offset` | 1.50 °C | 0.07 °C |
| `defrost_replay` | 16.87 °C | 1.04 °C |
| `compoff_replay` | 8.22 °C | 0.73 °C |

**한계**

- `drift`(서서히 조작)는 통신이 끊기는 조건에서 탐지가 늦어진다.
- 전력이 끊겨도 30분 중 14분 이하이고 한 번에 5분 미만이면 두절 경보가 울리지 않는다.
- 온도 채널 두절 경보가 울리는 동안에는 위변조를 탐지하지 못한다.

조건과 전체 표는 [docs/results.md](docs/results.md), 단계별 진행 상황은 [docs/progress.md](docs/progress.md)에 있다.

## 🗂️ 메시지 API (MQTT)

REST API 대신 MQTT 토픽으로 통신한다. 토픽 앞에는 `bft/v1/{site}/{fridge}/`가 붙는다.

| 토픽 | 내용 | 서명 |
|---|---|:---:|
| `{node}/tele` | 측정값. `pwr`(전력), `env`(온도) 노드가 10초마다 발행 | ✅ |
| `{node}/status` | 온라인 상태 (retain, LWT). 참고용 | – |
| `det/est` | 1분마다 내는 실제 온도 추정값과 모듈별 점수 | ✅ |
| `det/alarm` | 경보 시작·종료 | ✅ |

👉 [메시지 규약 전체 보기 (v1.7)](docs/interfaces.md)

## ⚙ 기술 스택

### Back-end · 탐지
<div>
<img src="https://img.shields.io/badge/Python%203.12-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.12">
<img src="https://img.shields.io/badge/scikit--learn-F7931E?style=for-the-badge&logo=scikitlearn&logoColor=white" alt="scikit-learn">
<img src="https://img.shields.io/badge/pandas-150458?style=for-the-badge&logo=pandas&logoColor=white" alt="pandas">
<img src="https://img.shields.io/badge/Mosquitto-3C5280?style=for-the-badge&logo=eclipsemosquitto&logoColor=white" alt="Mosquitto">
<img src="https://img.shields.io/badge/InfluxDB-22ADF6?style=for-the-badge&logo=influxdb&logoColor=white" alt="InfluxDB">
</div>

### 모니터링 · Infra
<div>
<img src="https://img.shields.io/badge/Grafana-F46800?style=for-the-badge&logo=grafana&logoColor=white" alt="Grafana">
<img src="https://img.shields.io/badge/Prometheus-E6522C?style=for-the-badge&logo=prometheus&logoColor=white" alt="Prometheus">
<img src="https://img.shields.io/badge/Telegram-26A5E4?style=for-the-badge&logo=telegram&logoColor=white" alt="Telegram">
<img src="https://img.shields.io/badge/Docker%20Compose-2496ED?style=for-the-badge&logo=docker&logoColor=white" alt="Docker Compose">
<img src="https://img.shields.io/badge/GitHub%20Actions-2088FF?style=for-the-badge&logo=githubactions&logoColor=white" alt="GitHub Actions">
</div>

### Firmware · 테스트
<div>
<img src="https://img.shields.io/badge/ESP32-E7352C?style=for-the-badge&logo=espressif&logoColor=white" alt="ESP32">
<img src="https://img.shields.io/badge/Arduino-00878F?style=for-the-badge&logo=arduino&logoColor=white" alt="Arduino">
<img src="https://img.shields.io/badge/PlatformIO-F5822A?style=for-the-badge&logo=platformio&logoColor=white" alt="PlatformIO">
<img src="https://img.shields.io/badge/pytest-0A9EDC?style=for-the-badge&logo=pytest&logoColor=white" alt="pytest">
</div>

## 🛠️ 프로젝트 아키텍처

전체 흐름은 맨 위 그림에 있다.

- 게이트웨이 compose의 서비스는 `broker`, `collector`, `influx`, `chrony`다(bucket 초기화용 `buckets` 포함). 탐지 엔진과 대시보드는 따로 실행한다.
- 측정값(`tele`)과 탐지 결과(`det/est`, `det/alarm`)는 노드별 HMAC-SHA256으로 서명한다. 온라인 상태(`status`, 접속이 끊길 때의 LWT 포함)는 서명하지 않는 참고용이다.
- 수신 측은 서명, 재전송(`boot`·`seq`), 신선도를 검사한다.
- 자세한 형식은 [`docs/interfaces.md`](docs/interfaces.md) (v1.7)에 있다.

<details>
<summary><b>신뢰 경계와 데이터 흐름 (논문용 구성도)</b></summary>

![시스템 구성도: 제어망(비신뢰), 대역 외 전력 계측(신뢰 1), 게이트웨이 TCB(신뢰 2)의 경계와 데이터 흐름](docs/figures/system-architecture-ko.png)

신뢰 경계와 데이터 흐름. 실선은 서명 메시지, 점선은 서명하지 않는 `status`·LWT, 열린 화살촉은 물리·저장·조회 경로다. 논문용 원본은 [`docs/figures/`](docs/figures/README.md)에 있다(한국어 [PDF](docs/figures/system-architecture-ko.pdf)·[SVG](docs/figures/system-architecture-ko.svg), English [PDF](docs/figures/system-architecture-en.pdf)·[SVG](docs/figures/system-architecture-en.svg), 175 mm 2단 폭 기준). 신뢰 구역의 근거는 [`docs/research/threat-model.md`](docs/research/threat-model.md) 2장에 있다.

</details>

## 🤔 기술적 이슈와 해결 과정

| 문제 | 해결 | 결과 |
|---|---|---|
| 온도 표본이 늦게 오면 탐지가 **경보 없이 멈춤** ([#154](https://github.com/Jakpae/blood-fridge-testbed/issues/154)) | 표본이 올 때까지 최대 90초 기다리고, 두절되면 `env_lost` 경보를 보냄 ([#157](https://github.com/Jakpae/blood-fridge-testbed/pull/157)) | 20±5초 지연에서 탐지 4/60 → **60/60** |
| **정상 운전에서 위변조 오경보** ([#173](https://github.com/Jakpae/blood-fridge-testbed/issues/173)) | 열모델, 가상 센서, 임계값 규칙을 고침 ([#183](https://github.com/Jakpae/blood-fridge-testbed/pull/183)) | 정상 1,000일 오경보 104건 → **20건** |
| 전력 두절 중 제상이 시작되면 **오경보** ([#190](https://github.com/Jakpae/blood-fridge-testbed/issues/190)) | 제상 주기를 배워 한 주기에 한 번만 인정 | 오경보 회차 113/136 → **2/136**. 대신 전력을 완전히 막은 공격에서 `drift` 탐지가 44분 → 51분으로 늦어짐 |
| 다른 계정이 노드의 **client ID로 접속해 연결을 끊음** ([#135](https://github.com/Jakpae/blood-fridge-testbed/issues/135)) | 계정마다 client ID를 하나로 고정 ([#140](https://github.com/Jakpae/blood-fridge-testbed/pull/140)) | 시험용 브로커에서 재현한 도용 접속을 거부 |
| 탐지기를 재시작하면 **30분 동안 경보가 꺼짐** ([#69](https://github.com/Jakpae/blood-fridge-testbed/issues/69)) | 엔진 상태를 1분마다 저장하고 이어서 씀 ([#70](https://github.com/Jakpae/blood-fridge-testbed/pull/70)) | 공백 30분 이내면 끊김 없이 처리한 결과와 같음 |

자세한 조건과 한계는 [docs/results.md](docs/results.md)에 있다.

## 🚀 빠른 시작

하드웨어 없이 실행할 수 있다. Windows PowerShell 기준이고, 저장소 루트에서 실행한다. 두 가지 경로가 있다.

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

<details>
<summary><b>경로 2: 게이트웨이 경유 (수집·저장·대시보드까지)</b></summary>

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

# 창 2: 가상 냉장고. 게이트웨이를 거칠 때는 --speed 300 이하 (emulator/README.md). 약 3분 20초 걸린다
# 시작 시각을 과거로 주면 재생이 끝날 때 지금 시각에 닿아, 대시보드의 "최근 3시간"에 바로 보인다
$start = (Get-Date).AddMinutes(-396).ToString("yyyy-MM-ddTHH:mm")
python -m emulator --keys-file gateway/.env --auth-file gateway/.env --speed 120 --duration-min 400 --attack offset --at 300 --start $start
```

실시간 재생(`--speed 1`)을 할 때는 `CLOCK=wall` 그대로 두고, 탐지기의 `--clock message`도 뺀다. 대시보드(Grafana, 알림)까지 보려면 [`dashboard/README.md`](dashboard/README.md)를 따라 읽기 전용 토큰을 만들고, 대시보드 MQTT 계정 비밀번호 `MQTT_DASHBOARD`를 `gateway/.env`와 `dashboard/.env`에 같은 값으로 넣은 뒤 `dashboard/`에서 `docker compose up --build -d`를 실행한다. 자세한 옵션은 각 폴더의 README를 본다.

</details>

<details>
<summary><b>🎯 공격 시나리오 8종</b></summary>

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

</details>

<details>
<summary><b>🧪 테스트와 CI</b></summary>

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

</details>

## 📁 폴더 구조

| 폴더 | 내용 | 문서 |
|---|---|---|
| `simulation/` | 아이디어톤 시뮬레이션 코드 원본 (기준선, 수정하지 않음) | [README](simulation/README.md) |
| `emulator/` | 가상 노드: 하드웨어 없이 규약대로 데이터를 발행한다 | [README](emulator/README.md) |
| `detection/` | 실시간 탐지 엔진(simulation에서 포팅), 평가·내보내기 도구 | [README](detection/README.md) |
| `gateway/` | MQTT 브로커, 수집기, InfluxDB, NTP (`docker compose`) | [README](gateway/README.md) |
| `firmware/` | ESP32 펌웨어 (전력 노드, 환경 노드, PlatformIO) | [README](firmware/README.md) |
| `network/` | 성능 측정, 실험 실행기, 공격·손상 주입 | [README](network/README.md), [실행기](network/experiments/README.md) |
| `dashboard/` | 대시보드(Grafana)와 경보 알림(텔레그램·메일) | [README](dashboard/README.md) |
| `hardware/` | BOM, 핀맵, 배선도, 안전 수칙, 데이터시트 | [README](hardware/README.md) |
| `data/` | 실측 데이터 (원본은 git에 올리지 않음) | |
| `docs/` | 인터페이스 규약, 에이전트 배정, 연구 문서(`research/`), 그림(`figures/`) | [interfaces.md](docs/interfaces.md), [research](docs/research/README.md), [figures](docs/figures/README.md) |

<details>
<summary><b>📚 문서 안내</b></summary>

| 문서 | 내용 |
|---|---|
| [`docs/results.md`](docs/results.md) | 실험 결과와 알려진 한계 |
| [`docs/progress.md`](docs/progress.md) | 진행 현황과 사람이 정할 일 |
| [`docs/interfaces.md`](docs/interfaces.md) | 인터페이스 규약 v1.7: 토픽, 메시지 형식, 단위, 서명·검증 순서, 기본 설정 |
| [`docs/research/literature.md`](docs/research/literature.md) | 선행연구 26편과 2026년 냉장설비 공격 사례(출처 구분) |
| [`docs/research/threat-model.md`](docs/research/threat-model.md) | 보호 자산, 신뢰 구역, 공격자 계층, 공격 표면과 방어 매핑 |
| [`docs/research/experiment-design.md`](docs/research/experiment-design.md) | 연구 질문, 실험 조건, 지표, 사람 결정 항목(D1~D8) |
| [`docs/research/paper-outline.md`](docs/research/paper-outline.md) | 논문 목차 |
| [`docs/research/paper-draft.md`](docs/research/paper-draft.md) | 논문 초안 1~6장 (서론 ~ 논의 및 한계). 초록과 결론은 ESP32 실측 뒤에 쓴다 |
| [`hardware/README.md`](hardware/README.md) | BOM, 핀맵, 배선도, 안전 수칙, 데이터시트 목록 |
| [`hardware/bringup.md`](hardware/bringup.md) | 실물 노드 점검과 정상 운전 데이터 수집 절차 |
| [`docs/agent-assignments.md`](docs/agent-assignments.md) | 에이전트별 이슈 배정과 교차 리뷰 규칙 |

</details>

<details>
<summary><b>🔌 하드웨어 준비</b></summary>

- 부품과 예산은 [`hardware/BOM.md`](hardware/BOM.md)에 있다. 최소 구성은 약 44만 원, 권장 구성은 약 72만~90만 원이다. AC 라인 분리기(기본안, #86) 값은 국내가를 확인하지 못해 빠져 있다.
- **냉장고 선택 기준**
  - **컴프레서식이어야 한다.** 펠티어식은 쓸 수 없다. 와인셀러는 펠티어식이 많으니 반드시 확인한다.
  - **정속형(비인버터)이 좋다.** 인버터식은 탐지 모델을 확장해야 한다.
  - **제상 히터가 있으면** 공격 7종을 모두 재현할 수 있다. 직냉식은 5종과 결측만 가능하다.
- AC 220V 배선 전에 [`hardware/safety.md`](hardware/safety.md)의 체크리스트를 확인한다.

</details>

## ⚠️ 안전 원칙

- 실제 혈액 보관 장비에는 연결하지 않는다. 실험용 냉장고만 사용한다.
- 공격 실험은 연구실 **격리망**에서만 수행한다.

## 💁 만든 사람

| 개발 |
|:---:|
| <img src="https://github.com/Jakpae.png?size=120" width="120" alt="Jakpae"/> |
| [Jakpae](https://github.com/Jakpae) |

구현과 문서 작업은 AI 에이전트(Claude, GPT, Gemini)와 나눠서 했다. 규약 변경 승인, 실험 기준 결정, merge는 사람이 한다.

- 공통 규칙: [`AGENTS.md`](AGENTS.md). 이슈 하나에 브랜치 하나, PR 하나로 작업하고, 담당 폴더만 수정한다.
- 인터페이스 규약 (모든 구성요소의 기준): [`docs/interfaces.md`](docs/interfaces.md)
- 에이전트별 배정: [`docs/agent-assignments.md`](docs/agent-assignments.md)
- CI와 브랜치 보호: [`.github/CI.md`](.github/CI.md)
