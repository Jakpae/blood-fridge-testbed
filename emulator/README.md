# emulator: 가상 혈액 냉장고 노드

하드웨어 없이 전체 파이프라인(게이트웨이 → 탐지 → 대시보드 → 네트워크 실험)을 개발할 수 있도록 만든 가상 노드다.
`simulation/`의 물리 모델(`sim.py`)과 공격 수식(`attacks.py`)을 **수정 없이 불러와서**, 그 결과를 `docs/interfaces.md` v1 규약대로 MQTT로 발행한다.

발행하는 토픽은 냉장고 하나마다 아래와 같다.

| 토픽 | 내용 |
|---|---|
| `bft/v1/{site}/{fridge}/pwr/tele` | W, V, I, PF, Wh, Ta (서명됨) |
| `bft/v1/{site}/{fridge}/env/tele` | T(표시 온도, 공격 대상), Te(증발기 온도), P(kPa) (서명됨) |
| `bft/v1/{site}/{fridge}/gt/tele` | T_true, door, attack (정답, 평가 전용, 서명됨) |
| `bft/v1/{site}/{fridge}/{node}/status` | retain + LWT |

## 설치

저장소 루트에서 실행한다.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r emulator/requirements.txt
```

## 실행

```powershell
# 1) 노드 키 만들기 (한 번만). 게이트웨이 .env를 이미 만들었다면 그 파일을 그대로 써도 된다.
python -m emulator keygen --fridges 1 --with-det --out .env

# 2) 브로커로 발행 (1초에 시뮬레이션 1분)
python -m emulator --broker localhost --keys-file .env --speed 60

# 공격 주입: 30시간째부터 히터를 강제로 켜고 어제 기록을 틀어 준다
python -m emulator --keys-file .env --speed 60 --attack defrost_replay --at 1800

# 게이트웨이(#5) 브로커에 계정으로 접속 + TLS
python -m emulator --keys-file gateway/.env --auth-file gateway/.env --tls --cafile gateway/certs/generated/ca.crt --speed 60

# 브로커 없이 메시지 확인 (JSON Lines)
python -m emulator --stdout --keys-file .env --speed 0 --duration-min 5
```

**실물 노드와 동시에 실행하지 않는다.** 게이트웨이는 계정마다 client ID를 하나로 정해 둔다(#135). 에뮬레이터의 `pwr`·`env`는 펌웨어와 같은 ID(`lab01-fr01-pwr`)를 쓰므로, 같은 냉장고 이름의 실물 노드가 접속해 있으면 서로 연결을 끊는다. 에뮬레이터를 두 개 띄울 때도 마찬가지다. `gt`는 에뮬레이터에만 있어 `emu-lab01-fr01-gt`를 쓴다.

### 주요 옵션

| 옵션 | 기본값 | 설명 |
|---|---|---|
| `--speed` | 1 | 재생 배율. 1은 실시간, 60은 1초에 1분, 0은 최대 속도 (시뮬레이션 1분마다 브로커 수신 확인을 기다려 노드 간 진행 차이를 1분 안으로 묶는다). **게이트웨이를 거쳐 탐지기까지 돌릴 때는 300 이하**를 쓴다. 0(초당 약 16분)에서는 탐지기가 따라가지 못해, 브로커가 탐지기 대기열(1000건)이 넘친 메시지를 버렸다. 이 한도는 엔진이 1분에 약 45 ms를 쓰던 때 정한 값이고, 약 7 ms로 빨라진 뒤(#176)에는 다시 재지 않았다 |
| `--duration-min` | 2880 | 시나리오 길이 [분] (2일) |
| `--start` | 다음 정각 분 | 시뮬레이션 시작 시각 (예: `2026-12-20T09:00`). 시간대를 적지 않으면 PC의 현지 시각으로 읽는다. UTC로 주려면 끝에 `Z`를 붙인다. 하루 주기(외기 온도, 문 열림, 제상)를 결정한다. 생략하고 `--speed 1`이면 실제 UTC 시각에 맞춰 보내고, 접속이 늦어 이미 5초 넘게 지난 표본은 건너뛴다 |
| `--fridges` | 1 | 냉장고 수. `fr01`, `fr02`, …는 `simulation/config.py`의 냉장고 8종 파라미터를 차례로 쓴다 |
| `--attack`, `--at`, `--attack-len` | — | `simulation/attacks.py`의 공격 이름, 시작 [분], 길이 [분] |
| `--attack-fridge` | fr01 | 공격할 냉장고 |
| `--seed` | 2026 | 같은 시드면 같은 데이터가 나온다 |
| `--no-gt` | — | 정답 데이터를 발행하지 않는다 |
| `--keys-file` | — | `BFT_KEY_*`가 담긴 .env (없으면 환경변수) |
| `--intra` | `hold` | 한 분 안의 10초 표본 6개. `hold`는 분 값을 그대로 6번 보낸다. `interp`는 `T`·`P`·`Ta`를 이웃한 분 사이로 보간한다. 두 경우 모두 분 평균은 같다 (아래 "분 안 변동") |
| `--noise` | 0 | `--intra interp`에서 10초 표본에 더하는 센서 잡음 배율. 1이면 `T` 0.05 °C, `P` 0.5 kPa, `W` 2 W, `Ta` 0.05 °C (가정값) |
| `--auth-file` | — | MQTT 계정 .env. `MQTT_FR01_PWR`(계정 `fr01-pwr`)를 먼저 찾고, 없으면 `MQTT_PWR`(계정 `pwr`)를 쓴다 |

공격 종류는 `offset`, `spike`, `drift`, `multi`, `defrost_freeze`, `defrost_replay`, `compoff_replay`, `missing`이다.
- `defrost_*`와 `compoff_replay`는 실제 설비 조작이 함께 일어나므로, 공격이 시나리오 끝까지 이어진다.
- `*_replay`는 하루 전 기록을 쓰므로 `--at`이 1440 이상이어야 한다.

## 동작 방식과 규약 해석

- **1분 값을 10초마다 6번 발행한다.** 기본(`--intra hold`)에서는 한 분 안의 메시지 6개가 그 분의 시뮬레이션 값과 같다. 그래서 탐지기가 UTC 1분 단위로 평균을 내면 `simulation/`의 1분 값과 같아진다(반올림 오차만 남는다).
- **분 안 변동 (`--intra interp`, `--noise`)**
  - 왜 필요한가: `hold`에서는 10초 표본을 일부 잃어도 분 평균이 그대로다. 그래서 독립 손실 실험(#68 B-09)이 "한 분 전체가 빠지는 경우"만 시험하게 된다.
  - 어떻게 만드나: `interp`는 `T`·`P`·`Ta`를 분 중심 사이로 선형 보간하고, `--noise`만큼 센서 잡음을 더한다. `W`는 운전 상태가 분 단위 계단이라 보간하지 않고 잡음만 더한다.
  - 공격 경계: `T`·`P`는 공격 경계를 넘어 보간하지 않는다. 위조되지 않은 분의 표본은 같은 시드의 정상 재생과 같다(#100). #94 버전은 공격 시작 직전 분에 위조값이 섞였으므로, 그때 만든 `interp` 결과는 다시 만들어야 한다.
  - 분 평균: 보간과 잡음 모두 분 평균이 시뮬레이션 값과 같도록 보정한다. 6개를 모두 받으면 탐지 입력이 `hold`와 같고, 일부를 잃으면 분 평균이 달라진다.
  - 예외: 대기 전력 근처에서 잡음으로 `W`가 음수가 되면 0으로 자른다.
  - 확인한 것: `--intra interp --noise 1`과 10초 표본 20% 독립 손실에서도 `offset` 공격을 0~5분 안에 탐지했고, 공격 전 오경보는 없었다 (`detection/tests/test_intra_minute.py`).
- **`ts`는 10초 평균 구간의 시작 시각이다.** (00:00:00, 00:00:10, …, 00:00:50) 그래야 메시지가 자기 분 구간에 들어간다.
  - 규약에 이 부분이 정해져 있지 않아서 `docs/interfaces.md` 보완을 제안해 두었다.
- **`V`, `I`, `PF`, `Wh`는 합성값이다.** `simulation/`에는 W만 있어서 W에서 계산했다. 탐지에는 W만 쓴다.
- **`Te`는 시뮬레이션 압력을 R-134a 포화온도로 바꾼 값이고, `P`는 같은 압력을 kPa로 바꾼 값이다.**
- **결측(`missing` 공격)이면 `env/tele`에서 `T` 키를 뺀다.**
- **`boot`는 `emulator/.state/boot.json`에 저장한다.** 실행할 때마다 1씩 늘어나고, `seq`는 0부터 다시 시작한다. 이 폴더는 git에 올리지 않는다.
- **노드마다 MQTT 클라이언트를 따로 만든다.** 노드별 계정과 LWT를 갖게 하기 위해서다. 브로커의 CONNACK을 받은 뒤에 발행을 시작하고, 끝낼 때 모든 QoS 1 전송 확인(PUBACK)을 기다린다.

## 테스트

```powershell
pytest emulator/tests -q
# 실제 Mosquitto를 거치는 통합 테스트까지 돌리려면:
$env:MOSQUITTO_BIN = "C:\path\to\mosquitto.exe"; pytest emulator/tests -q
```

| 테스트 | 확인하는 것 |
|---|---|
| `test_scenario.py` | 공격 8종 모두 `simulation/attacks.py`의 `make_episode()`와 값이 같다 |
| `test_envelope.py` | 봉투 형식, 고정 테스트 벡터, 변조·재전송·ID 불일치 판정 |
| `test_runner.py` | 모든 메시지가 규약 6장 검증을 통과한다. ts 격자, seq와 boot 증가, 1분 평균이 시나리오와 같다, 결측 처리. `interp`·잡음에서도 분 평균이 같고, 일부 손실이면 분 평균이 달라진다. 공격 8종 모두 위조되지 않은 분의 표본이 정상 재생과 같다 |
| `test_live_mqtt.py` | Mosquitto를 거쳐 메시지가 빠짐없이 전달되고 검증을 통과한다 (Mosquitto가 없으면 건너뜀) |

`tests/spec_verifier.py`는 `docs/interfaces.md` 6장을 문서 그대로 옮긴 **테스트 전용 참조 구현**이다. 실제 수신 검증은 게이트웨이(`gateway/collector/integrity.py`, #5)가 한다.
