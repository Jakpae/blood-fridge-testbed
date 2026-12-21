# detection: 실시간 위변조 탐지 엔진

`simulation/`의 배치 탐지(`detect.py`, `models.py`, `step3_evaluate.py`의 복원 로직)를 **1분 단위 스트리밍**으로 옮겼다. 원본 코드는 수정하지 않고 불러와 쓴다.

```
pwr/tele, env/tele (10초, 서명)
  → 수신 검증 (gateway/collector/integrity.py, 없으면 같은 규칙의 대체 구현)
     ok만 집계한다. late(30초~1시간 늦게 온 tele, 규약 v1.2)는 (boot, seq)만 갱신하고 버린다
  → UTC 1분 구간 평균 (binning.py)
  → 엔진 (engine.py): 전력 상태(GMM) → 가상 온도 센서 → 열모델 30분 굴림 → 표준화 → CUSUM → 경보
  → det/est (매분), det/alarm (경보 시작·끝), 둘 다 det 키로 서명
```

## 설치

저장소 루트에서 실행한다.

```powershell
pip install -r detection/requirements.txt
```

## 사용법

```powershell
# 1) 학습 아티팩트 만들기
python -m detection calibrate --sim 0 --quick --out detection/artifacts/fr01.joblib  # simulation 냉장고 0번 (에뮬레이터 fr01), 약 20초
python -m detection calibrate --sim 0 --out detection/artifacts/fr01.joblib          # step1과 같은 분량, 약 2~3분
python -m detection calibrate --csv data/fr01_normal.csv --out detection/artifacts/fr01.joblib  # 실측 정상 운전 (1분 간격, 4일 이상)

# 2) 실시간 탐지 (에뮬레이터를 가속 재생할 때는 --clock message)
python -m detection run --artifact detection/artifacts/fr01.joblib --keys-file .env --clock message
python -m detection run --artifact detection/artifacts/fr01.joblib --keys-file gateway/.env --auth-file gateway/.env --tls --cafile gateway/certs/generated/ca.crt

# 3) 오프라인 재생 (1분 CSV → 결과 CSV). 네트워크 실험(#8)에서 손실·지연을 준 데이터를 비교할 때 쓴다.
python -m detection replay --artifact detection/artifacts/fr01.joblib --csv episode.csv --out result.csv
```

에뮬레이터와 함께 돌려 보기:
```powershell
python -m emulator keygen --with-det --out .env
python -m detection calibrate --sim 0 --quick --out detection/artifacts/fr01.joblib
python -m detection run --artifact detection/artifacts/fr01.joblib --keys-file .env --clock message   # 창 1
python -m emulator --keys-file .env --speed 0 --duration-min 400 --attack offset --at 300               # 창 2
```

### `run` 옵션

| 옵션 | 기본값 | 설명 |
|---|---|---|
| `--clock` | `wall` | `wall`: 벽시계로 구간을 닫고 신선도(stale, future)를 검사한다. `message`: 메시지 ts로 구간을 닫고 신선도 검사를 생략한다 (규약 5장, 에뮬레이터 가속용) |
| `--grace-ms` | 15000 | 구간을 닫기 전에 늦은 메시지를 기다리는 시간. wall 모드에서 25000 이상이면 det/est가 stale이 될 수 있어 경고한다 |
| `--stall-s` | 10 | message 모드: 노드별 진행 시각 중 **가장 늦은 노드**를 기준으로 구간을 닫는다. 한 노드의 메시지가 이만큼(초) 안 오면 멈춘 것으로 보고 빼고 닫는다 (그 노드 값은 결측) |
| `--stall-ms` | 1800000 | message 모드: 노드 간 메시지 시각 차이가 이만큼 벌어지면 무조건 닫는다 (메모리 상한) |
| `--idle-close-s` | 30 | message 모드: 메시지가 이만큼 끊기면 남은 구간을 닫는다 (유한 재생의 마지막 분). 종료할 때도 남은 구간을 닫는다. wall 모드는 종료할 때 이미 끝나고 grace가 지난 구간만 닫고, 진행 중인 분은 버린다 (미래 시각 발행 방지) |
| `--keys-file` | — | `BFT_KEY_*` (pwr, env는 검증용, det는 서명용) |
| `--auth-file` | — | MQTT 계정. `MQTT_FR01_DET`(계정 `fr01-det`)를 먼저 찾고, 없으면 `MQTT_DET`(계정 `det`) |
| `--state-dir` | `detection/.state` | 재전송 방지 카운터 `last_{site}_{fridge}.json`과 엔진 상태 `engine_{site}_{fridge}.json`을 저장하는 곳 |
| `--no-resume` | — | 저장한 엔진 상태를 쓰지 않고 예열 30분부터 다시 시작한다 |
| `--resume-max-gap-min` | 30 | 재시작 공백(분)이 이보다 길면 저장한 엔진 상태를 버리고 예열부터 다시 한다 |
| `--state-every-min` | 1 | 엔진 상태를 이 분마다 저장한다 (종료할 때도 저장) |
| `--power-lost-min` | 5 | 전력값(`W`)이 이 분 수만큼 연속으로 없으면 `det/alarm`으로 `power_lost` 경보를 보낸다. 최근 30분 중 15분 이상 없을 때도 보낸다 (아래 "전력 채널 두절") |
| `--max-minutes` | — | 이번 실행에서 이 분 수를 처리하면 끝낸다 (테스트용) |

### 재시작과 엔진 상태

탐지기를 다시 켜도 처음 30분 예열 동안 경보가 꺼지지 않도록, 엔진 상태(최근 1440분 버퍼, CUSUM 누적값, 경보 진행 상태)를 1분마다 `engine_{site}_{fridge}.json`에 저장했다가 이어 쓴다.

- **이어 쓰는 조건**은 세 가지다. 같은 아티팩트로 저장한 상태여야 하고, 시각이 거꾸로 가지 않아야 한다. 또 공백이 `--resume-max-gap-min` 이하여야 한다. 공백은 wall 시계에서는 지금 시각, message 시계에서는 재시작 뒤 첫 tele 시각으로 잰다. 조건이 맞지 않거나 파일이 깨졌으면 경고를 남기고 예열부터 다시 한다.
- **꺼져 있던 분은 빈 구간으로 메운다.** 엔진은 연속된 분을 가정하므로 통신이 끊긴 분과 같게 처리한다 (`T`는 결측, `W`·`Ta`는 직전 값). 이 분들의 `det/est`와 경보 이벤트는 발행하지 않고 로그에만 남긴다. 지난 시각이라 게이트웨이가 `stale`로 거부하기 때문이다.
- 이어 쓰면 끊김 없이 한 번에 처리한 것과 결과가 **소수점까지 같다**. 경보가 켜진 상태에서 재시작해도 시작 이벤트를 다시 보내지 않는다 (`test_resume.py`).
- 상태 파일은 약 0.5 MB다. 1분마다 원자적으로(임시 파일 → 이름 바꾸기) 덮어쓴다.

### 전력 채널 두절 (`power_lost`, 규약 v1.4, #82, #136)

전력 노드가 끊기거나 그 메시지만 막혀도 위변조 점수로는 드러나지 않는다. 전력이 독립 증거라는 전제가 깨진 상태이므로 위변조 경보와 따로 알린다.

- 전력값이 `--power-lost-min`분(기본 5) 연속 없으면 `det/alarm` `{"event": "start", "module": "power_lost", "sensors": "?", "onset_ts": 처음 빠진 분}`을 보낸다.
- **드문드문 끊겨도 알린다 (#136).** 최근 30분 중 15분 이상 전력값이 없으면 연속이 아니어도 `start`를 보낸다. 4분 끊고 1분 통과시키기를 반복하면 18분째에 울린다.
- `end`는 전력이 들어온 분에, 최근 30분 중 없는 분이 15분보다 적거나 전력이 5분(`--power-lost-min`) 연속 들어왔으면 보낸다. 14분 이하의 두절은 복구한 분에 바로 끝난다.
- 통신 손실 조건(#120, 양 채널, 시드 30개)에서 새 규칙 때문에 추가로 울린 시드는 없다. 손실이 2분 이하로 이어지는 조건에서는 두 규칙 모두 한 번도 울리지 않았다.
- 끊긴 동안에도 `det/est`는 계속 낸다 (복원 온도에는 직전 전력값 사용). 탐지기를 켠 뒤 전력이 한 번도 오지 않으면 `det/est`는 없고 `power_lost`만 나간다.
- 탐지기가 꺼져 있던 공백(재시작, 아래 절)은 두절로 세지 않는다. 두절 상태는 엔진 상태 파일에 함께 저장해서, 재시작 뒤에 `start`를 다시 보내지 않는다.
- `evaluate`는 `power_lost`를 위변조 탐지·오경보에서 빼고 `power_lost_alarms`로 따로 센다.
- 에뮬레이터(시드 5)로 전력 노드를 10·30·60·120분 끊어 보았다. 모두 5분째에 `start`가 나갔다. `end`는 10분 두절이면 복구한 분에, 30분 이상이면 복구하고 5분째에 나간다.

### 전력이 빠진 동안의 위변조 검사 (#124)

빠진 분을 직전 상태로 단정하면, 두절 중에 지나간 냉각 가동을 놓쳐 열모델(`thermal`) 오경보가 난다. 그 경보가 이어지는 동안 시작된 공격은 새 경보로 잡히지 않는다. 그래서 빠진 분의 운전 상태를 "모름"으로 둔다.

- **`thermal`**: 두절 내내 냉각한 예측과 내내 정지한 예측 사이를 가능한 온도 범위로 본다. 보고 온도가 범위 안이면 판단을 보류하고(누적 점수 유지), 벗어나면 벗어난 만큼만 센다.
- **짧은 두절**: 앞뒤 상태가 같고 5분(`HIDDEN_CYCLE_MIN`)보다 짧으면 상태를 아는 것으로 본다. 시뮬레이션 냉장고에서 냉각은 보통 5분 이상, 정지는 14분 이상 이어지기 때문이다. 실물 냉장고에서는 이 값을 다시 확인해야 한다.
- **`switch`**: 두절과 맞닿은 켜짐·꺼짐은 실제 시각을 모르므로 쓰지 않는다.
- 복원(`T_est`)과 가상 센서는 지금처럼 직전 값을 쓴다.

수정 전후 비교 (양 채널 20% 연속 손실, B-09와 같은 입력, 시드 30개. 탐지는 종류별 최소~최대, `spike`는 무손실에서도 27/30이라 뺐다):

| 연속 손실 | 오경보 전 → 후 | 탐지/30 전 → 후 |
|---|---:|---:|
| 30틱 (5분) | 17 → 1 | 28~29 → 30 |
| 90틱 (15분) | 28 → 0 | 20~23 → 30 |
| 180틱 (30분) | 23 → 0 | 21~22 → 26~30 |

정상 운전 중 전력만 한 번 끊었을 때 (시드 20개) 오경보: 10분 8 → 0건, 30분과 60분 각각 17 → 0건, 120분 17 → 3건.

한계:
- **전력이 끊긴 동안에는 온도·압력을 함께 위조하는 재생 공격을 거의 잡지 못한다.** 공격 시작과 함께 전력을 완전히 막으면 재생 공격 탐지가 17/20에서 4/20이 된다. 이전의 17건은 공격이 없어도 17/20에서 울리던 오경보와 구별되지 않는 값이다. 이때는 `power_lost`가 5분째에 울린다(20/20).
- `power_lost`가 울리지 않게 10분마다 4분씩 막는 공격은 20/20 탐지한다. 재생 공격의 탐지 지연 중앙값은 1.5~4분 늘어난다.
- 5분마다 4분씩 막아도 공격 6종을 모두 15/15 탐지했다(`spike`는 막지 않을 때와 같은 14/15). 지연 중앙값은 최대 13분 늘어난다(`defrost_freeze` 8 → 21분). 이때는 `power_lost`도 울린다(#136). 이 검사에 맞춰 새로 설계한 공격은 시험하지 않았다.
- 90틱 이상의 두절이 반복되면 재생 공격의 탐지가 늦어지고 그만큼 복원 오차도 커질 수 있다.
- 120분 두절에서 남은 오경보는 전력이 돌아온 직후 2~4분짜리 `virtual` 경보다. 가상 센서가 쓰는 상태 지속 시간이 틀어지기 때문이다.

## 원본 배치와의 차이 (의도된 것)

1. **미래를 보지 않는다.**
   - 원본 `PowerState.predict()`는 5분보다 짧은 '제상'을 냉각으로 고치는데, 이때 미래 데이터를 본다. 그래서 제상이 시작된 직후 몇 분은 스트리밍에서 아직 냉각으로 보일 수 있다.
   - **"그 시점까지의 데이터만으로 돌린 배치"와는 원신호가 소수점까지 같다** (테스트로 확인).
2. **원인 판별 구간이 다르다.**
   - 배치는 [경보 시점, 에피소드 끝]을 쓴다. 스트리밍은 경보가 시작될 때 [추정 시작, 지금]을 쓰고, 경보가 이어지는 동안 [경보 시점, 지금]으로 매분 다시 판별한다.
   - 경보 시작 이벤트의 `sensors`는 첫 판단이고, 끝 이벤트의 `sensors`가 최종 판단이다.
3. **입력이 빠졌을 때**
   - 전력(`W`, `Ta`)이 빠진 분은 복원에는 직전 값을 이어 쓰고, 열모델 검사에서는 운전 상태를 모르는 것으로 둔다 (위 "전력이 빠진 동안의 위변조 검사"). 5분 넘게 이어지면 `power_lost` 경보를 따로 낸다.
   - 온도(`T`)가 빠진 분은 마지막 보고값에서 열모델로 굴린 값을 `T_est`로 낸다. 원본 누락 복원의 "열 모델(전력)" 방식과 같다.
4. **예열 30분**: 탐지기를 처음 켠 뒤 30분(`WINDOW_H`)은 경보를 내지 않는다. 원본의 임계값과 평가도 이 구간을 제외한다. 재시작할 때는 저장한 엔진 상태를 이어 써서 예열을 건너뛴다 (아래 "재시작과 엔진 상태").
5. **압력 입력**
   - 실물에서는 압력 대신 증발기 온도 `Te`를 쓴다. 엔진에는 `psat_r134a(Te)`로 바꿔서 넣는다.
   - 가상 센서는 `tsat_r134a(P)`, 즉 증발 온도를 입력으로 쓰므로, 냉매 종류와 상관없이 `Te`를 그대로 쓰는 것과 같다.

## 복원 온도 `T_est`

| 상황 | 방법 (`method`) |
|---|---|
| 경보 없음, 보고값 있음 | 보고값 그대로 (`reported`) |
| 경보 없음, 보고값 결측 | 마지막 보고값에서 열모델로 굴린 값 (`gap_thermal`) |
| 경보, 원인 `T` 또는 `?` | 가상 온도 센서 (`virtual`) |
| 경보, 원인 `T+P` | 추정 시작 직전 보고값에서 전력 기반 열모델로 굴린 값 (`thermal`) |

## 성능

| 환경 | 1분 구간 처리 시간 |
|---|---|
| Ryzen 5 7500F, Windows 11, Python 3.12 | **약 45 ms** |
| Raspberry Pi 5 | (미측정) 몇 배 느리더라도 1분 주기에는 여유가 있을 것으로 예상 |

대부분의 시간은 열모델 30분 굴림(보정층 `HistGradientBoostingRegressor.predict`를 30번 호출)에 쓴다.

## 테스트

```powershell
pytest detection/tests -q                                   # 약 3분 (학습 아티팩트를 한 번 만든다)
$env:MOSQUITTO_BIN = "C:\path\to\mosquitto.exe"; pytest detection/tests -q   # 종단 간 테스트 포함
```

| 테스트 | 확인하는 것 |
|---|---|
| `test_engine_regression.py` | 원신호 8종이 "그 시점까지만 넣은 배치"와 정확히 같다. 공격 4종(`offset`, `multi`, `defrost_replay`, `compoff_replay`)의 첫 경보가 전체 배치와 5분 안에서 같다. 공격 전에는 경보가 없다. 복원 오차가 보고값보다 작다. 결측 구간을 복원한다. 전력 결측은 직전 값으로 채운다 |
| `test_binning.py` | 1분 평균, grace, 빈 구간 생성, 늦은 메시지 처리, Te → P 변환 |
| `test_service.py` | 에뮬레이터 메시지 3,960건이 모두 검증을 통과하고, det/est와 det/alarm이 규약대로 서명되며, 공격 시작 추정이 실제와 10분 안에 든다 |
| `test_late.py` | 규약 v1.2 `late`: 30 s / 3600 s 경계, `det/*`는 30 s 초과면 `stale`, `late`보다 `replay`가 먼저다. 서비스는 `late`에서 `(boot, seq)`만 갱신한다. `export`는 `late`를 넣거나 뺄 수 있다. 게이트웨이 `verify()`와 같은지도 비교한다 (게이트웨이가 아직 v1.2 전이면 건너뜀) |
| `test_power_lost.py` | 전력 5분 두절에서 `power_lost` start·end와 시각, 서명. 4분 끊김은 경보 없음. 4분 끊고 1분 통과시키기를 반복하면 울림(#136). 전력이 한 번도 안 와도 알림. 재시작해도 start를 다시 보내지 않음. 재시작 공백은 두절로 세지 않음. `evaluate`가 오경보와 따로 셈 |
| `test_resume.py` | 재시작 뒤 엔진 상태를 이어 쓰면 끊김 없는 처리와 결과가 같다 (공격 직전, 경보 중 재시작). 이어 쓰지 않으면 30분 동안 경보가 없다. 꺼져 있던 분은 메우고 발행하지 않는다. 공백이 길거나, 시각이 거꾸로 가거나, 파일이 깨졌거나 다른 아티팩트이면 새로 시작한다 |
| `test_power_gap.py` | 두절 중에 숨은 냉각 가동으로 오경보가 나지 않음. 전력을 10분마다 4분씩 막아도 재생 공격을 잡음. 빠진 분의 가능한 상태. 이전 형식의 엔진 상태 파일을 이어 씀 |
| `test_hardening.py` | 비ASCII 태그는 수신 루프를 멈추지 않고 `auth_fail`이다 (대체 구현과 게이트웨이 모두). 학습 CSV의 10분 넘는 전력 결측은 거부한다. 읽기 전용 토큰을 먼저 쓴다 |
| `test_intra_minute.py` | 에뮬레이터 분 안 변동(`--intra interp --noise 1`)과 10초 표본 20% 손실에서도 `offset`을 5분 안에 탐지하고 공격 전 오경보가 없다 |
| `test_live_pipeline.py` | 에뮬레이터 프로세스 → Mosquitto → 탐지기 프로세스 → 경보 수신 (Mosquitto가 없으면 건너뜀) |

## 평가와 내보내기 (InfluxDB)

```powershell
# 정답(gt)과 탐지 결과(det)를 비교한다. 에뮬레이터 시각이 미래면 --stop을 직접 지정한다.
python -m detection evaluate --env-file gateway/influx-secrets/read/.env --start 2026-12-20T00:00:00Z --stop 2026-12-22T00:00:00Z --out eval.csv
# 측정값을 1분 CSV로 내보낸다 (실측 보정 calibrate --csv의 입력)
python -m detection export --env-file gateway/influx-secrets/read/.env --fridge fr01 --start -7d --out data/fr01_normal.csv
```

`export`와 `evaluate`는 조회만 합니다. 토큰은 읽기 전용 `INFLUX_READ_TOKEN`을 먼저 쓰고, 없으면 `INFLUX_TOKEN`(관리자 토큰)을 씁니다. 찾는 곳은 `--env-file`과 환경변수입니다. 게이트웨이 #85 이후에는 `gateway/.env`에 토큰이 없고, 읽기 전용 토큰은 `gateway/influx-secrets/read/.env`에 있습니다. InfluxDB 주소가 기본값(`http://127.0.0.1:8086`)과 다르면 `--influx-url`이나 `INFLUX_URL`로 지정합니다.

`calibrate --csv`는 10분(`GAP_FILL_MIN`)까지의 결측만 메웁니다. `T`·`P`는 선형 보간하고 `W`·`Ta`는 직전 값을 씁니다. 그보다 긴 결측이 있으면 멈추고, 그 구간을 빼고 다시 내보내라고 알립니다. 전력이 몇 시간 끊긴 구간이 평평한 값으로 학습되지 않게 하기 위해서입니다.

정답(gt/tele)은 `gt` bucket(게이트웨이 #22 이후)과 `--bucket`(기본 `tele`, 분리 전 데이터)을 합쳐 읽습니다. 조회 범위가 분리 시점을 걸쳐도 정답이 빠지지 않습니다.

시각 기준이 다른 점에 주의합니다. gt는 10초 구간 **시작** 시각이고, det/est·det/alarm은 1분 구간 **끝** 시각(`bin_ts + 60초`)으로 저장됩니다. `evaluate`는 det를 1분 늦춘 범위로 읽은 뒤 구간 시작이 `[--start, --stop)` 안인 것만 씁니다. `--start`와 `--stop`은 UTC 분 단위로 내려서 세 종류 모두 같은 분을 고릅니다 (예: 12:00:30 → 12:00). 마지막 분의 det는 탐지기가 분이 끝나고 grace(기본 15초) 뒤에 발행하므로, `--stop now()`로 조회할 때는 분이 바뀌고 15초 넘게 지난 뒤에 실행합니다.

`export`의 압력(`P`, bar)은 실시간 탐지기와 같은 규칙으로 만듭니다. 10초 표본마다 P(kPa)가 있으면 P, 없으면 Te를 포화압력으로 바꾼 뒤 1분 평균을 냅니다.

**늦게 도착한 표본 (`late`, 규약 v1.2, #27).** 연결이 끊긴 동안 노드가 보관했다가 30초~1시간 뒤에 보낸 표본은 게이트웨이가 `late=true` 필드를 붙여 저장합니다. 실시간 탐지기는 이 표본을 쓰지 않으므로, 그 분은 실시간으로는 결측입니다.
- `export`(기본)는 `late` 표본을 평균에 넣습니다. 그 CSV를 `replay`에 넣으면 결측 구간을 사후에 복원한 결과를 얻습니다.
- `export --exclude-late`는 `late`를 빼서 실시간 탐지기가 본 입력을 그대로 재현합니다.
- 두 경우 모두 `late_n` 열에 그 분의 `late` 표본 수(pwr + env)를 남깁니다. 두 결과를 비교하면 저장 후 전달이 복원 오차를 얼마나 줄이는지 볼 수 있습니다 (실험 B-06).

```powershell
python -m detection export --env-file gateway/influx-secrets/read/.env --start -1d --out with_late.csv
python -m detection export --env-file gateway/influx-secrets/read/.env --start -1d --exclude-late --out realtime.csv
python -m detection replay --artifact detection/artifacts/fr01.joblib --csv with_late.csv --out restored.csv
```

`evaluate`가 내는 지표 (`detection/evaluate.py`):

| 지표 | 정의 |
|---|---|
| `detected`, `delay_min` | 공격 구간 안에서 처음 시작된 경보, 공격 시작부터의 지연 [분] |
| `onset_err_min` | 추정한 조작 시작 − 실제 공격 시작 [분] |
| `MAE_reported` / `MAE_restored` | 공격 구간 중 경보가 켜진 분의 보고 온도 오차와 복원 온도 오차 |
| `MAE_reported_all` / `MAE_restored_all` | 경보와 관계없이 공격 구간 전체로 잰 같은 오차. 미탐이 있는 조건끼리 비교할 때 쓴다 |
| `reported_min` / `restored_min` | 위 두 값의 평균에 실제로 쓴 분 수 (값이 빈 분은 뺀다) |
| `delay_obs_min` | 탐지했으면 탐지 지연, 미탐이면 공격 길이. `detected`와 함께 중도절단 자료로 쓴다 |
| `alarm_before` | 공격 직전 분에 이미 경보가 켜져 있었는지. 새 경보가 없어 미탐으로 센 회차를 구별한다 |
| `control_alarms`, `control_detected` | 공격이 없는 기록에서, `evaluate(..., control_window=(시작 ms, 끝 ms))`로 준 구간 안에 시작된 경보 수와 유무 |
| `false_alarms`, `false_alarms_per_day` | 공격 구간 밖에서 시작된 경보 |
| `aftermath_alarms` | 공격이 끝난 뒤 60분 안에 시작된 경보 (오경보와 따로 센다) |
| `margin_6c_min` | 실제 온도가 처음 6°C를 넘은 분 - 첫 경보 분. 양수면 넘기 전에 경보 (공격 구간별) |
| `exceeded_6c`, `alarm_before_6c` | 6°C를 넘은 공격 수, 그중 넘기 전에 경보가 울린 수 |
| `missing_MAE` | `missing` 구간에서 보고값이 없을 때 복원 온도 오차 |

탐지율은 "공격 구간 안에 경보가 있었는가"만 보므로 경보의 원인까지 증명하지는 않는다. 같은 시드의 공격 없는 회차(`none`)를 같은 구간의 `control_window`로 평가해, 공격이 없어도 울렸을 경보를 함께 보고한다.

게이트웨이 전체 구성(TLS, ACL)에서 확인한 결과: `drift` 공격(150분)을 넣었을 때 37분 만에 탐지했다. 복원 오차는 보고값 0.94 °C → 복원값 0.06 °C였다.

## 아직 남은 것

- **경보가 풀리지 않을 수 있다.** 공격이 끝나도 `switch` 같은 CUSUM 점수는 다음 전환 시점까지 값을 유지해서 경보가 계속 켜져 있을 수 있다. 원본 평가에는 공격 종료가 없어서 다루지 않은 부분이다. 운영에서는 운영자가 확인하고 초기화하는 절차가 필요하다 (후속 과제).

- `integrity.py`는 게이트웨이 구현(`gateway/collector/integrity.py`)이 있으면 그것을 쓴다. 대체 구현도 규약 v1.2(`late`)까지 반영했고, 게이트웨이 구현과 판정이 같은지 `test_late.py`로 비교한다.
- 탐지기가 받은 노드별 마지막 `(boot, seq)`는 `--state-dir`의 `last_{site}_{fridge}.json`에 1분마다 저장한다. 재시작해도 이미 받은 메시지는 replay로 거부한다.
- 재시작 공백 동안 끝난 경보의 끝 이벤트는 `det/alarm`으로 발행하지 않는다. 재시작 뒤 첫 `det/est`의 `alarm=false`로만 알 수 있다.
- 엔진 상태는 탐지기 프로세스가 갑자기 죽으면 마지막 저장(기본 1분 전)까지만 남는다. 그 뒤 처리한 분은 재시작할 때 빈 구간으로 다시 메운다.
- 실측 데이터 보정(`calibrate --csv`)은 `export` 출력 형식으로 시험했지만(결측, P·Te 혼합, 저장·재로딩), 실물 데이터로는 하드웨어가 생긴 뒤에 검증한다. 실측에는 정답 운전 상태가 없어 '전력 상태 정확도'는 `측정 불가`로 나온다. 인버터 냉장고는 모델 확장이 필요하다 (#16 리뷰 참고).
