# 로컬 반복 실험

## YAML 시나리오와 탐지 평가

Python 3.12 이상과 Mosquitto 2.x가 필요하다. 저장소 루트에 #14 에뮬레이터, #25 탐지 평가 모듈, gateway/collector/integrity.py와 #29 측정 모듈이 있어야 한다. #25 브랜치의 e06ec488에서 확인했다. 아래 명령을 루트에서 실행한다.

```sh
python -m pip install -r emulator/requirements.txt -r detection/requirements.txt -r network/experiments/requirements.txt
python -m network.experiments scenario network/experiments/example.yaml --output network/experiments/results/run01
```

기존 결과를 덮어쓰지 않으므로 매번 새 출력 디렉터리를 지정한다. 기본 동작은 냉장고 인덱스별로 `detection calibrate --sim N --quick`을 한 번 실행해 임시 모델을 학습하는 것이다. 직접 학습한 모델을 재사용하려면 `--models`로 fr01.joblib, fr02.joblib 등이 들어 있는 디렉터리를 지정한다. 출처를 신뢰할 수 없는 모델은 불러오지 않는다.

아직 #25가 병합되기 전이라면 아래 PowerShell 명령으로 현재 브랜치를 유지한 채 검증에 사용한 커밋과 로컬 실행기를 조합할 수 있다. 로컬 Python 3.12와 Mosquitto를 사용하며, 임시 폴더에서 만든 결과는 실행 후 출력되는 경로에 남는다.

```powershell
$runDir = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))
git archive -o "$runDir/stack.tar" e06ec488 emulator simulation detection gateway/collector/integrity.py
tar -xf "$runDir/stack.tar" -C $runDir
Copy-Item -Recurse -LiteralPath network -Destination "$runDir/network"
Push-Location $runDir
try {
    py -3.12 -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r detection/requirements.txt -r network/experiments/requirements.txt
    .\.venv\Scripts\python.exe -m network.experiments scenario network/experiments/example.yaml --output run01
    Write-Output "$runDir/run01"
} finally {
    Pop-Location
}
```

### 설정

- [example.yaml](example.yaml)은 냉장고 두 대를 330분 동안 재생한다. fr01에만 250분부터 80분간 온도 편차가 있고 fr02는 정상 대조군이다. `attack`을 생략하거나 null로 두면 모두 정상이다. 지원하는 합성 센서 조건은 offset, spike, drift, multi, missing이다. at과 length는 시작 후 경과 분과 지속 분이다. length 생략 시 남은 구간을 쓴다.
- fridges는 1~8, minutes는 양의 정수, start는 시간대가 있는 분 경계다. UTC로 정규화한다. 에뮬레이터의 실제 시드는 첫 냉장고부터 seed에 1000씩 더한다. repeat 횟수만큼 같은 조건으로 각각 새 브로커와 임시 키를 사용한다. timeout은 회차당 제한 시간(초)이다. 모델 학습은 대당 최소 300초의 제한 시간을 별도로 둔다.
- measurements에서 evaluate, observe, verdict 중 출력할 항목을 고른다. speed는 0이고 시계는 message다. injection은 비워 둔 예약 필드다. 외부 명령이나 대상 주소는 허용하지 않는다.
- 127.0.0.1에만 바인딩한 임시 Mosquitto에서 평가기가 구독 승인을 받고 냉장고별 탐지기의 온라인 상태를 확인한 다음 발행을 시작한다. 탐지기는 전력·환경만 구독한다. 평가기는 게이트웨이의 verify로 검증을 통과한 gt·det 메시지만 #25의 from_messages와 evaluate에 넘긴다. 모든 노드의 종료 상태까지 기다리며 정답과 추정값의 분 구간이 불완전하면 평가를 중단한다.

### 출력

| 항목 | 파일 | 기준 |
| --- | --- | --- |
| evaluate | impairment_episodes.csv | #24 설계 6.1절과 #25의 에피소드·요약 필드. 정상 및 missing은 detected가 비어 있고 결측 복원은 missing_MAE로 표시한다. start_min은 epoch 분이다. |
| observe | overhead_metrics.csv | #29 Observations로 토픽별 크기와 중복·누락을 계산한다. 연결 시간은 평가기 한 연결의 값이 반복된다. |
| verdict | verdict.csv | 게이트웨이 검증 결과를 회차별 임시 SQLite에 기록하고 #29 verdicts로 집계한다. 실제 Compose 수집기나 InfluxDB는 기동하지 않는다. |

msg_received_ratio는 전력·환경 ok 건수를 예상 건수(분당 12건)로 나눈 값이다. rmse_est는 분별 실제 온도 평균과 추정값의 전체 기간 RMSE다. MAE 두 열은 #25가 계산한 경보 활성 구간 기준이다. loss_pct·delay_ms·jitter_ms의 0은 무주입 설정값이다. 가속 시각의 지연, 신선도 비율, 미승인 late_ratio, 전송선 바이트와 ESP32 측정치는 비워 둔다.

테스트는 `python -m pytest network/tests network/experiments/tests -q`로 실행한다. `BFT_NETWORK_LIVE=1`로 기본 브로커 시험을 켜고, `BFT_SCENARIO_MODELS`를 직접 학습한 fr01.joblib와 fr02.joblib의 디렉터리로 지정하면 실제 2대 시나리오까지 확인한다.

## 기본 측정 모드

에뮬레이터 한 대가 정상 표본을 보내면 #29의 `network observe`가 전력과 환경 토픽의 연결 시간, 페이로드 크기, 봉투 오버헤드와 표본 수를 측정한다. 실험마다 새 브로커를 127.0.0.1의 임시 포트에서만 실행한다. 외부 브로커 주소나 추가 실행 명령은 받지 않는다.

## 준비 및 실행

Python 3.12 이상, Mosquitto 2.x, #14의 `emulator/` 및 `simulation/`이 필요하다. Mosquitto가 PATH에 없으면 환경변수 `MOSQUITTO_BIN`에 실행 파일 경로를 넣는다. 아래 명령은 저장소 루트에서 실행한다.

```sh
python -m pip install -r network/requirements.txt -r emulator/requirements.txt
python -m network.experiments --minutes 2 --repeat 2 --seed 2026 --start 2026-12-20T00:00:00Z > baseline.csv
```

#14가 아직 병합되지 않은 경우 아래 PowerShell 예시로 에뮬레이터와 현재 로컬 작업본을 임시 폴더에 따로 복사해 시험할 수 있다. Docker에 Python 3.12, Mosquitto 및 양쪽 의존성이 설치된 로컬 이미지 `bf25-runtime`이 있는 환경용이다.

```powershell
$work = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))
git archive -o "$work/emulator.tar" ca41d4d emulator simulation
$net = (Resolve-Path network).Path
docker run --rm --network none -v "${net}:/app/network:ro" -v "${work}:/src:ro" -w /app bf25-runtime sh -c "tar xf /src/emulator.tar && python -m network.experiments --repeat 2" > baseline.csv
```

## 결과 해석

- 기본값은 2분, 1회, 시드 2026, 시작 시각 2026-12-20 00:00 UTC다. `--start`는 시간대가 있는 분 경계로 지정한다. 매회 같은 시드와 UTC 시작 시각을 사용한다.
- 구독 승인 후 에뮬레이터를 `--speed 0 --no-gt`로 실행한다. 키와 부팅 상태는 임시 디렉터리에서만 사용하고 종료 시 정리한다. `--timeout`은 키 생성과 각 구독의 제한 시간(기본 60초)이다. 회차 전체에는 브로커 시작 등을 위해 10초를 더 준다.
- CSV는 반복 번호와 토픽별로 한 행씩 출력한다. `expected`는 토픽당 분 수 × 6이다. 예상 고유 표본 수와 일치하고 중복, 형식 오류, 순번 누락이 모두 0일 때만 `complete=1`이다. 첫 표본이나 마지막 표본이 빠져도 예상 건수로 확인할 수 있다.
- `connect_ms`는 회차당 하나의 구독자 연결 시간으로 두 행에 반복된다. `envelope_bytes_mean`은 메시지별 봉투 추가 바이트의 평균이다. 가속 재생이므로 벽시계 지연은 비워 둔다. 게이트웨이와 탐지기는 실행하지 않는다.
- 종료 코드는 전부 정상일 때 0, 불완전한 행이 있을 때 1, 인자 오류·시간 초과·프로세스 실패 시 2다. 실패 전 이미 출력된 회차는 CSV에 남을 수 있다.

## 검증

```sh
python -m pytest network/experiments/tests -q
```

실제 로컬 브로커에서 반복 실행과 중도 실패 후 정리를 확인하려면 `BFT_NETWORK_LIVE=1`을 설정하고 같은 시험을 실행한다. PowerShell에서는 `$env:BFT_NETWORK_LIVE = "1"`을 사용한다.
