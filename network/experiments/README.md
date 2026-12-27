# 로컬 반복 실험

## EXP-C 보안 전송 비용 (C-01~05)

Python 3.12 이상과 `network/experiments/requirements.txt`, Mosquitto 2, OpenSSL 3을 준비한다.
저장소 루트에서 일반 사용자로 실행한다. 필요하면 `MOSQUITTO_BIN`과 `OPENSSL_BIN`에 실행 파일의
절대 경로를 지정한다. 1883과 8883이 모두 비어 있어야 한다. 전용 네트워크 공간을 권장한다.

```sh
python -m pip install -r network/experiments/requirements.txt
python -m pytest network/experiments/tests/test_expc.py -q
BFT_EXPC_LIVE=1 python -m pytest network/experiments/tests/test_expc.py -q
```

### M1 맥북에서 Docker로 재측정

이전 측정과 같은 Linux 네트워크 스택과 Mosquitto를 사용한다. Docker Desktop에서
ARM64 Linux 컨테이너 하나로 세 시드를 연속 실행한다. 빌드용 임시 폴더에는 의존성 목록만 복사한다.
아래 명령은 저장소 루트에서 같은 터미널로 실행한다.

```sh
(
set -e
ctx=$(mktemp -d)
for dir in network network/experiments detection; do
  mkdir -p "$ctx/$dir"
  cp "$dir/requirements.txt" "$ctx/$dir/"
done
docker build --platform linux/arm64 -t bft-expc:m1 -f - "$ctx" <<'DOCKER'
FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends mosquitto openssl
COPY . /deps/
RUN python -m pip install --no-cache-dir -r /deps/network/experiments/requirements.txt
ENV PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
WORKDIR /repo
USER 1000:1000
DOCKER
)
```

macOS 호스트에서 CPU 이름과 실행 환경을 별도로 기록한다. 시드별 시작·종료 시각은
`run.log`에 남긴다. 호스트의 `top` 기록에서 첫 표본은 제외하고 각 시드 시간대의
`CPU usage` 행을 확인한다. 전체 사용률은 100%에서 idle 비율을 뺀 값이다.
저장소를 읽기 전용으로 연결하므로 시뮬레이션 설정이 만드는 폴더는 호스트에서 미리 만든다.

```sh
mkdir -p network/experiments/results simulation/data simulation/models simulation/results
out=$(mktemp -d "$PWD/network/experiments/results/expc-m1.XXXXXX")
echo "$out"
(
  set -e
  sysctl -n machdep.cpu.brand_string > "$out/host-cpu.txt"
  uname -m >> "$out/host-cpu.txt"
  top -l 0 -s 1 -n 0 > "$out/host-top.log" &
  sampler=$!
  trap 'kill "$sampler" 2>/dev/null || true' EXIT
  sleep 1
  kill -0 "$sampler"
  docker run --rm --platform linux/arm64 --network none --cpus 1 \
    -v "$PWD:/repo:ro" -v "$out:/out" bft-expc:m1 sh -ec '
      mosquitto -h | head -1
      for seed in 2026 2027 2028; do
        echo "start $seed $(date -u +%FT%TZ)"
        python -m network.experiments expc --seed "$seed" --output "/out/seed-$seed"
        echo "end $seed $(date -u +%FT%TZ)"
      done' > "$out/run.log" 2>&1
)
```

`host-top.log`의 현지 시각과 `run.log`의 UTC 시각을 맞춰 비교한다. 컨테이너의 `cpu.csv`는
Linux 가상 머신 기준일 수 있다. ARM64 Linux에서 CPU 이름이 비어 있거나 `unknown`이면
`host-cpu.txt`의 값을 보고한다.

### 측정 조건과 결과

매번 새 출력 경로를 쓴다. 임시 브로커는 127.0.0.1에만 바인딩한다. 서버 인증서와 개인키는
임시 폴더에 생성하며 클라이언트는 해당 인증서와 IP를 검증한다. 운영 브로커와 키를 공유하지 않는다.
plain·tls의 서명 없는 본문은 이 로컬 비교 실험에서만 사용한다.

| 조건 | 모드 | 포트 | MQTT 페이로드 |
| --- | --- | --- | --- |
| C-01 | plain | 1883 | 본문 |
| C-02 | hmac | 1883 | 서명 봉투 |
| C-03 | tls | 8883 | 본문 |
| C-04 | hmac_tls | 8883 | 서명 봉투 |

- 회차마다 시드로 모드 순서를 섞는다. 같은 가상 냉장고의 전력·환경 표본을 번갈아 보내며
  각 지속 연결에서 워밍업 50건을 제외하고 1,000건씩 30회 측정한다(모드별 30,000건). QoS 1로 한 건씩 보내고
  PUBACK과 구독자 수신을 모두 확인한 후 다음 건을 보낸다. 실제 10초 간격을 기다리지 않는다.
- `overhead_metrics.csv`의 `e2e_latency_ms`는 발행자의 본문 인코딩 직전부터 구독자의 디코딩
  완료까지 같은 PC의 단조 시계로 잰다. 서명 모드에는 봉투 생성과 검증을 포함한다. 에뮬레이터
  표본 생성과 수집 주기는 제외한다. `payload_bytes`는 MQTT 페이로드 길이다. TLS 레코드 등
  와이어 바이트와 실물 ESP32 연산·전력·에너지 열은 비운다.
- C-05는 모드별로 새 발행자 연결을 50회 수립한다. `connect_ms`는 TCP 연결 시작부터
  TLS 사용 시 핸드셰이크를 거쳐 MQTT CONNACK까지다. 인증서 로딩은 제외한다.
  지속 연결에서는 회차 첫 행에만 연결 시간을 기록한다. C-05에서는 메시지를 발행하지 않는다.
- `summary.csv`는 모드·연결 방식별 평균 페이로드와 지연·연결 시간의 중앙값(p50), p95, p99,
  최댓값(`_max`)과 유효 건수(`_n`)를 담는다. p95·p99는 순위를 올림한다. 순위가 마지막 한 건이 되는
  p95는 20건 미만, p99는 100건 미만에서 비운다. 지속 연결 수립 30회와 재연결 50회는 p99가 비고,
  각 모드의 지속 연결 메시지 30,000건은 두 백분위수를 모두 기록한다.
- `trial_summary.csv`는 회차·모드별 페이로드와 지연 중앙값, 연결 시간, 실행 순서를 남긴다.
  `paired_summary.csv`는 네 모드의 여섯 쌍에서 같은 회차의 중앙값 차이(`sec_mode − baseline`, ms)를
  먼저 구한 뒤 그 차이들의 중앙값과 95% 구간을 기록한다. 지속 연결은 지연과 연결 시간, 재연결은
  연결 시간을 비교한다. 시드별로 유효한 회차 쌍을 복원추출해 10,000번 중앙값을 구하고
  2.5·97.5백분위수를 쓴다. 2쌍 미만이면 구간은 비운다. 서로 다른 실행의 시드는 합치지 않는다.
- `summary.csv`에 CPU 이름, 실행 아키텍처, 측정 시간으로 가중한 평균 CPU 사용률을 기록한다.
  `cpu.csv`는 첫 연결부터 마지막 연결 종료까지 약 1초마다 시스템 전체 사용률(%), 구간 길이(초),
  UTC 종료 시각을 기록한다. 마지막 짧은 구간도 포함한다. 인증서 생성과 통계 계산은 제외한다.

### ESP32 실측 (#230)

보드에 올릴 펌웨어와 측정 방법은 [`firmware/bench/`](../../firmware/bench/README.md)에 있다. 여기서는 보드가 접속할 **시험 전용 브로커**와 기록 분석만 다룬다. 센서와 220V는 필요 없다. **실제 보드에서는 아직 재지 않았다.** 분석 도구는 합성 기록으로만 시험했다.

1. 격리망 주소(`10.42.0.0/24`)를 가진 Linux PC나 Raspberry Pi에서 게이트웨이의 브로커를 멈춘다(1883과 8883이 비어 있어야 한다). 시각 서버는 켜 둔다. 보드가 TLS 인증서를 검사하려면 시각이 필요하다.

   ```sh
   python -m pip install -r network/experiments/requirements.txt
   (cd gateway && docker compose stop broker collector && docker compose up -d chrony)
   python -m network.experiments esp32 broker --host 10.42.0.1
   ```

   Mosquitto 2, OpenSSL 3, `mosquitto_passwd`가 필요하고 일반 사용자로 실행한다. 처음 실행하면 `network/experiments/results/esp32-broker/`에 게이트웨이와 같은 방법으로 인증서를 새로 만들고, 비밀번호와 CA가 들어간 `secrets.h`를 둔다. 다음부터는 같은 값을 다시 쓴다. 이 폴더는 비밀값이 있으므로 공유하지 않는다. 계정은 `bench` 하나고 `bench/v1/esp32`에만 발행할 수 있다.

2. `secrets.h`를 `firmware/bench/src/`로 복사해 Wi-Fi 이름과 비밀번호를 채우고, 보드에 올려 시리얼을 `bench.log`로 저장한다. `BENCH,done`이 나올 때까지 둔다.
3. 표로 정리한다. 중간에 끊기거나 줄이 빠진 기록은 받지 않는다.

   ```sh
   python -m network.experiments esp32 analyze bench.log --output network/experiments/results/esp32-1
   python -m network.experiments esp32 analyze bench.log --output network/experiments/results/esp32-2 \
     --power current.csv --voltage 5.0
   ```

4. 끝나면 시험용 브로커를 Ctrl+C로 끄고 `(cd gateway && docker compose up -d)`로 게이트웨이를 다시 켠다.

`overhead_metrics.csv`(실험 설계 6장의 열), `summary.csv`(백분위), `paired_summary.csv`(회차별 중앙값의 차이와 95% 신뢰구간), `meta.csv`가 나온다. 실패가 있으면 `failures.csv`에 남고, 그 회차는 짝 비교에서 뺀다. 지속 연결은 5회차뿐이라 신뢰구간이 넓을 수 있다.

전류계 CSV는 `time_ms,current_ma` 열이 필요하고, 전압을 함께 쟀으면 `voltage_v`를 더한다. 보드의 GPIO 4를 같이 기록했으면 `marker` 열(0 또는 1)로 두 시계를 자동으로 맞춘다. 없으면 `--offset-ms`로 차이를 준다. `power.csv`의 `extra_mj_per_message`는 접속만 유지할 때보다 더 쓴 에너지를 메시지 수로 나눈 값이다. 도중에 실패한 모드는 `failed=1`로 표시하고 이 값을 비운다. 전력은 메시지마다 재는 값이 아니므로 `overhead_metrics.csv`의 `esp32_power_mw`와 `esp32_energy_mj`는 비워 둔다.

- `puback_ms`에는 무선 왕복, 브로커 처리, Wi-Fi 절전과 Nagle 지연이 들어간다. 보드와 브로커 모두 실제 노드와 게이트웨이처럼 기본 설정을 쓴다. 에뮬레이터 측정은 브로커에 `set_tcp_nodelay`를 켰으므로 조건이 다르다.
- 에뮬레이터 측정의 `e2e_latency_ms`(구독자가 받을 때까지)와는 재는 구간이 달라서 직접 비교하지 않고, 해당 열은 비워 둔다.
- 재연결 순간의 피크 전류와 에너지(C-05)는 보드가 접속 시각을 남기지 않아 자동으로 계산하지 않는다. 전류계 화면에서 따로 읽는다.
- 와이어 바이트는 pcap이 필요해 비워 둔다.

## 게이트웨이 탐지 부하 (C-06, #231)

냉장고 1, 4, 8대의 탐지기가 **같은 순간에** 1분 구간을 처리할 때의 시간, CPU, 메모리를 잰다. 게이트웨이로 쓸 기기(Raspberry Pi나 Linux PC)에서 다른 작업을 끄고 실행한다. 브로커와 Docker는 필요 없다.

```sh
python -m pip install -r network/experiments/requirements.txt
python -m network.experiments detection-load --output network/experiments/results/load-pi
```

- 냉장고마다 실제 운영처럼 탐지기 프로세스를 하나씩 띄운다. 24시간 버퍼가 찬 상태에서 서명된 10초 표본 12건을 넣고 서명 검사, 1분 평균, 엔진, 결과 서명, 상태 파일 저장까지 잰다. MQTT 전송, 브로커, DB, 대시보드의 부하는 들어가지 않는다.
- 회차마다 200분을 재고, 대수의 순서를 섞어 3회 반복한다(`--minutes`, `--repeat`, `--streams`).
- 모델이 있으면 `--models <폴더>`로 `fr01.joblib`~`fr08.joblib`을 준다. 없으면 대당 약 20초(PC 기준)씩 짧게 학습한다. Raspberry Pi에서는 `--jobs 2`로 준비 작업을 줄이는 편이 안전하다.
- `summary.csv`의 `one_*`는 탐지기 하나가 1분을 처리한 시간이고, `all_*`는 그 분에 가장 늦게 끝난 탐지기까지의 시간이다. `one_core_percent`는 모든 탐지기가 1분마다 쓴 CPU를 코어 하나의 60초로 나눈 값이다. `memory_total_mb`는 프로세스별 최대 메모리의 합이라, 함께 쓰는 라이브러리가 겹쳐 세어져 실제보다 크다.
- 경보가 없는 정상 표본으로 잰다. `minutes.csv`에 분마다의 값이 있다.

PC(Ryzen 5 7500F, Windows 11, Python 3.12)에서 잰 값이다. 대수마다 600분이고 엔진은 #190이다. **Raspberry Pi에서는 아직 재지 않았다.**

| 동시 탐지기 | 1대가 1분을 처리한 시간: 중앙값 / 95% / 최대 | 모두 끝날 때까지: 중앙값 / 95% / 최대 | CPU (코어 1개 기준) | 메모리: 1대 / 합계 |
|---|---|---|---|---|
| 1 | 14.9 / 16.8 / 22.2 ms | 14.9 / 16.8 / 22.2 ms | 0.03% | 156 / 156 MB |
| 4 | 16.3 / 21.2 / 31.6 ms | 18.1 / 22.6 / 31.6 ms | 0.11% | 155 / 621 MB |
| 8 | 21.4 / 24.5 / 58.0 ms | 23.6 / 25.7 / 58.0 ms | 0.27% | 156 / 1,237 MB |

## 손실률별 탐지·복원 실험

저장소 루트에서 Python 3.12 이상으로 실행한다. [실험 설계](../../docs/research/experiment-design.md)의
EXP-B를 기준으로 한다. 기본 모드 `replay`는 하드웨어, 브로커, 관리자 권한이 필요 없다.

```sh
python -m pip install -r network/experiments/requirements.txt
python -m network.experiments loss --trials 1 --kinds offset --output network/experiments/results/check
```

### B-09 순수 메시지 드롭

아래 예는 보간 표본에서 독립 손실과 12틱 연속 손실을 비교한다.
5개 손실률 × 2개 채널 조건 × 2개 손실 방식 × 5개 시나리오(정상 대조 포함) × 30회로 3,000행을 만든다.
0%에서는 같은 기준 에피소드를 반복 표기하므로 채널·손실 방식별 행을 독립 표본으로 합치지 않는다.
모델을 생략하면 실행마다 fr01용 간이 모델(`--quick`)을 한 번 임시 학습한다. 미리 학습해 반복 사용할 때는
직접 만든 신뢰할 수 있는 joblib 파일만 지정한다. 모든 실행에서 새 출력 폴더를 지정한다.

`loss`와 YAML `scenario` 모두 결과 폴더의 `models.csv`에 냉장고별 모델 파일의 SHA-256 지문과
실행 중 자동 학습 여부(`generated`)를 남긴다. `model_kind`는 파일의 보정 메타데이터에 따라
시뮬레이션 간이 학습은 `quick`, 정식 학습은 `full`, CSV 학습은 `csv`, 확인할 수 없으면 `unknown`이다.
정식 학습을 하려면 다음 예시의 보정 명령에서 `--quick`을 뺀다.

```sh
python -m detection calibrate --sim 0 --quick --out detection/artifacts/fr01.joblib
python -m network.experiments loss --artifact detection/artifacts/fr01.joblib --intra interp --noise 1 --burst-ticks 1 12 --targets env_only both --jobs 4 --output network/experiments/results/b09-interp
```

정상 대조 없이 공격 7종 전체와 더 긴 연속 손실을 비교하려면 위에서 만든 모델로 다음 명령을 실행한다.
독립 손실과 12·30·90·180틱(2·5·15·30분) 연속 손실, 두 채널 조건, 손실률 5개,
종류별 30개 시드로 에피소드 10,500행과 종류별 요약 350행을 만든다.

```sh
python -m network.experiments loss --artifact detection/artifacts/fr01.joblib --intra interp --noise 1 --burst-ticks 1 12 30 90 180 --targets env_only both --seed 2026 --trials 30 --rates 0 1 5 10 20 --kinds offset multi defrost_replay compoff_replay spike drift defrost_freeze --jobs 10 --output network/experiments/results/b09-seven
```

- `--rates 0 1 5 10 20`이 기본값이다. [기존 YAML](../impair/scenarios/)에서 설정을 읽는다.
  `--targets env_only`는 환경 채널만, `both`는 환경과 전력 채널 모두에 드롭을 적용한다. 기본값은 `env_only`다.
- `--kinds offset multi defrost_replay compoff_replay none`이 기본이다. `none`은 정상 대조군이다.
  `--kinds`를 지정하면 나열한 종류만 실행한다. `spike`, `drift`, `defrost_freeze`도 선택할 수 있다.
  가상 냉장고의 전날 기록을 먼저 생성하고 정상 240분과 시나리오 90분을 평가한다.
  `spike`는 90분 동안 변조가 한 번도 발생하지 않아도 탐지 평가에서는 한 에피소드로 센다.
  위 시드 중 2037·2044·2051이 이에 해당한다. 지연은 평가 구간 시작부터 재므로 첫 변조까지의 대기도 포함한다.
  `gt`는 평가에만 사용한다. 실제 장비와 연결하지 않는다.
- 기본 시작은 모의 운전 1440분이다. `--random-start`를 주면 시드로 둘째 날의 한 분을 선택한다.
  같은 시드의 모든 냉장고·조건·`none`은 같은 `window_start_sim_min`을 쓴다. 평가 전 240분과
  평가 90분은 고정한다. 위의 변조가 없던 시드 목록은 기본 시작 조건에서만 확인했다.
- 기본은 fr01 한 대다. 여러 대는 예를 들어 `--fridges 2 --models detection/artifacts`로 지정한다.
  냉장고별로 별도 시험하며 시드는 공유한다. 정식 보정은 위 학습 명령에서 `--quick`을 빼고
  `--sim 0`은 fr01.joblib, `--sim 1`은 fr02.joblib 순으로 준비한다(최대 8대).
  `--models`와 단일 모델 `--artifact`는 함께 쓸 수 없다. 지정한 파일이 없으면 중단한다.
- `--seed 2026 --trials 30`은 2026~2055의 대응 시드다. 같은 시나리오와 시드에서는 물리 궤적을
  고정한다. 같은 손실 방식과 길이에서는 두 채널의 난수열을 따로 생성하고, 환경 채널 손실 위치는
  `env_only`와 `both`에서 같다. 손실률을 높이면 앞서 빠진 표본도 계속 빠진다.
  `--jobs`는 시드 단위 병렬 작업 수다(기본 1).
- 기본값 `--intra hold --noise 0 --burst-ticks 1`은 기존 B-09의 분 안 고정값과 독립 손실을 유지한다.
  `--intra interp`는 [에뮬레이터](../../emulator/README.md)의 보간과 센서 잡음을 사용한다.
  잡음 배율은 이때 기본 1이며 실측값이 아니다. 0을 주면 잡음 없이 보간한다.
  전력 W는 계단을 유지하고 잡음만 더한다. 에뮬레이터가 분 평균을 보정한 후 전송 단위 반올림과
  음수 전력 제한을 적용하므로 무손실에서도 hold와 작은 차이가 생길 수 있다.
- `--burst-ticks`에는 공백으로 구분한 길이를 준다. 1은 10초 메시지마다 독립 추첨하는 `iid`다.
  N ≥ 2는 N틱 묶음을 통째로 빼는 `burst`다. 12틱은 120초이며 분 경계를 넘을 수 있다.
  채널당 묶음 수는 1,980틱 × 설정 손실률(0~1) ÷ N의 정수 부분에 소수 부분만큼의 확률로
  1을 더한다. 시작점을 무작위 순서로 뽑아 묶음 사이에 최소 한 틱을 남긴다. 실현 손실률은
  `1 - env_received / 1980`, `1 - pwr_received / 1980`으로 채널별 확인한다.
  긴 묶음에서는 설정 손실률이 양수여도 한 묶음도 빠지지 않을 수 있다. 예를 들어 180틱·1%는
  채널당 한 묶음이 빠질 확률이 0.11이고, 그때 실현 손실률은 약 9.09%다.
  보간과 연속 손실 옵션은 오프라인 B-09 전용이다.
- 검증한 10초 메시지를 채널별로 선별한 뒤 탐지기의 `MinuteBinner`로 UTC 분 평균을 낸다.
  환경의 T·P와 전력의 W·Ta는 각각 살아남은 표본만 사용한다. P는 kPa에서 bar로 변환한다.
  한 분 전체가 빠진 채널은 결측으로 두고 빈 분도 유지한다. hold는 동일값의 반복 덧셈 오차를
  피하려고 살아남은 첫 값만 쓴다. 수신 건수는 모든 표본을 센다.
- 같은 에피소드에서 네 필드의 분별 값과 결측이 모두 같을 때만 평가 결과를 재사용한다.
  같은 시드 안에서 처음 239분의 입력이 일치하면 탐지기 상태와 해당 구간 출력을 복사해 이어 간다.
  #103부터 정상 분의 T·P 보간에는 공격 구간의 변조값을 쓰지 않는다.
  이전 실험과 동일하게 마지막 정상 분부터 다시 계산한다.
- `detection replay`와 같은 `StreamingDetector.process`를 호출한다. 경보 발생·해제 이벤트를 보존하고
  `detection.evaluate`로 평가한다. 오프라인 시각은 기본 예열 시작을 0분으로 두고 무작위 시작 시 선택한 만큼 이동한다.
- `clock=ideal`은 이 실험 CSV의 표기다. 순서가 유지되고 살아남은 메시지가 10초 구간 종료와 동시에
  도착한다고 가정해 게이트웨이의 `verify`에 `now_ms=ts+10000`을 넣는다. 이 조건에서
  이상적 재생에서는 분 끝에 즉시 경보를 낸 것으로 채점한다. 누락된 표본을 기다리는 시간은 없다.
  `late_ratio`와 `stale_ratio`는 0이다. 실제 전송 지연이나 TCP 재전송은 측정하지 않는다.

### 실시간 QoS 1과 신선도 경계

Linux의 전용 시험 환경에서만 실행한다. root 권한, 네트워크 네임스페이스 생성·전환 권한,
veth와 netem을 지원하는 커널, `ip`, `tc`, `mosquitto`가 필요하다. `BFT_NETWORK_LIVE=1`을
명시해야 한다. 조건당 330분에 연결·정리 시간이 더 걸리므로 먼저 조건 하나를 고른다.

```sh
BFT_NETWORK_LIVE=1 python -m network.experiments loss --mode live --rates 5 --targets env_only both --kinds offset --trials 1 --output network/experiments/results/qos1
BFT_NETWORK_LIVE=1 python -m network.experiments loss --mode edge --kinds defrost_replay --trials 1 --output network/experiments/results/b06
```

매회 송신기와 Mosquitto를 외부 경로가 없는 별도의 새 네트워크 네임스페이스에 둔다.
양쪽에서 루프백을 켜고 두 veth 쌍의 MAC 주소와 양방향 이웃 항목을 고정한다.
송신기의 paho가 로컬 소켓을 열 수 있고, 긴 지연 중에도 ARP 응답을 기다리지 않는다.
가상 링크 `bft0`에만 `network.impair.netem.impairment`를 적용한다. 구독자는 `bft1`을 사용하며
`env_only`에서는 전력 발행도 이 경로로 보낸다. 외부 주소나 호스트 인터페이스 이름은 입력받지 않는다.
실험이 끝나면 브로커와 두 네임스페이스를 정리한다. 임시 서명 키는 메모리에서만 사용한다.

- `live`는 B-00~04 및 양 채널 비교 B-07이다. 패킷 손실률과 MQTT 메시지 누락률은 다르다.
  QoS 1과 TCP에서 재전송이 일어난다. 물리 궤적 시드는 대응시키지만 커널 손실 순서는 달라질 수 있다.
- `edge`는 B-06 전용이다. 환경 채널에 5±1초, YAML의 20±5초, 35±2초를 차례로 적용한다.
  한 조건만 실행하려면 위의 `--mode edge` 명령에 `--edge-delay-ms 20000`처럼
  5000, 20000, 35000 중 하나를 지정한다. 해당 조건의 지터는 그대로 유지한다.
  여러 컨테이너에 나눠 실행할 때는 각각 다른 `--output` 디렉터리를 지정한다.
  10초 구간의 시작이 `ts`이고 발행은 구간 끝이므로 설정 지연과 수신 시각 차이를 구분한다.
- `clock=wall`은 실제 구독 시각과 서명된 시각을 비교한다. 같은 수신 기록을 두 번 집계한다.
  `online`은 규약 v1.5에 따라 마감 전 도착한 `ok`와 `late`를 쓴다. 분이 끝나고 두 노드 모두
  해당 분의 마지막 표본(:50)이나 이후 표본을 보냈으면 즉시 닫는다. 아니면 분 끝부터 최대 90초를
  기다린다. 기한과 동시에 도착하면 구간을 먼저 닫는다. 수신 기록으로 재구성한 마감 시각을
  경보 시각으로 사용한다. #172 평가기는 경보가 발생한 구간 기준의 탐지 지연(`delay_min`)과
  대기까지 포함한 알림 지연(`alert_delay_min`, 소수 분)을 구분한다. 알림 지연은 회차 CSV에 기록하고
  두 요약에 중앙값과 유효 회차 수를 남긴다. 해당 필드가 없는 이전 평가기에서는 값이 비고 건수는 0이다.
  `stored`는 저장 가능한 `ok`와 `late`를 원래 측정 분에 복원하는 사후 재생이다. 경보 시각은
  대기 없이 분 끝으로 두므로 실시간 지연으로 해석하지 않는다. InfluxDB는 실행하지 않는다.
  두 경우 모두 30초 초과~3600초 이하를 `late`, 3600초 초과를 `stale`로 판정한다.
  마지막 발행 후 최대 120초까지만 수신을 기다린다. 수신되지 않은 메시지는 판정 분모에서 제외한다.

### 결과와 테스트

- `impairment_episodes.csv`에는 실험 설계 6.1절의 에피소드 필드와 채널별 수신 수·결측 분 수가 있다.
  `msg_received_ratio`는 두 채널의 수용 건수(`ok`+`late`)를 기대 건수(330 × 12)로 나눈다.
  `late_ratio`와 `stale_ratio`는 각각 수신 판정 전체에 대한 비율이다. 분모가 없으면 비워 둔다.
  `grace_drops`는 실시간 구간 마감 뒤 도착한 `ok`·`late` 건수다.
- 실시간 회차는 설정 `delay_ms`와 함께 수신 시각에서 표본 시작 시각을 뺀 나이(ms)를 기록한다.
  `age_samples`, `age_median_ms`, `age_p95_ms`(순위 올림), `age_max_ms`는 전체 채널 기준이다.
  `env_`와 `pwr_` 접두사는 각 채널 기준이다. 10초 수집 시간도 포함한다. `ok/late/stale/future` 표본을
  요약 그룹별로 합친 뒤 계산하며, 동일 수신 기록의 online과 stored는 각자 요약한다.
- `MAE_reported_all`, `MAE_restored_all`은 경보와 무관하게 공격 구간 전체에서 구한다.
  `reported_min`, `restored_min`은 실제 오차 계산에 쓴 분 수다. `delay_obs_min`은 탐지 시 실제 지연,
  미탐 시 관찰 길이(90분)다. 이 다섯 열의 요약은 중앙값이며 관찰 시간 중앙값은 중도절단을
  보정한 탐지 지연 추정치로 해석할 수 없다. `detected`를 함께 본다.
- `none`은 같은 90분 구간에 시작된 경보 수(`control_alarms`)와 발생 여부(`control_detected`)를 남긴다.
  YAML 실행에서 공격받지 않은 냉장고는 설정된 공격 구간을 사용하며 공격 설정이 없으면 전체를 쓴다.
  `alarm_before`는 공격 직전 분의 경보 상태다. 전력 두절(`power_lost_alarms`)과 온도 두절(`env_lost_alarms`)은
  위변조 경보와 별도로 센다. 두 채널이 함께 끊기면 각각 집계한다.
  이 다섯 열은 요약에서 합계를 내며, 여부 열에는 해당 회차 비율(`_rate`)도 표시한다.
- `summary.csv`는 냉장고·시작 방식·전송 방식·시나리오·집계 방법·채널·손실률·지연·지터별 요약이다.
  `intra`, `noise`, `loss_model`, `burst_ticks`도 에피소드와 두 요약 파일에 기록하고 구분한다.
  탐지율은 정상 대조군을 제외한 에피소드 중 탐지된 비율이다. 수신·판정 비율은 산술평균,
  탐지 지연(`delay_min`, 분)과 보고·복원 MAE(°C)는 중앙값이다. 미탐의 지연과 경보 활성 구간이
  없는 MAE는 0으로 채우지 않는다. 각 지표의 `_n`은 유효 표본 수다.
- **손실 조건 비교에는 `summary_by_kind.csv`를 쓴다.** 공격 종류(`cps_attack`)마다 무손실 오차와
  지연의 분포가 달라서 여러 종류를 합친 중앙값은 손실의 영향을 가릴 수 있다.
  탐지율은 `hits`와 `episodes`를 함께 보고한다.
- `--rates`에 0을 포함하면 같은 공격·냉장고·시드에서 **해당 손실률 값 − 0% 값**을 먼저 구한다.
  채널, 보간·잡음, 손실 방식과 길이, 지연·지터, 전송 모드와 집계 방법도 일치해야 한다.
  실시간 B-01~04는 B-00과 짝짓고, 지연 전용 B-06은 제외한다.
  `delta_MAE_restored`·`delta_MAE_restored_all`(°C)과 `delta_delay_min`·`delta_delay_obs_min`(분)의 `_median`은 시드별 차이의 중앙값,
  `_mean`은 평균, `_n`은 양쪽 값이 모두 유효한 쌍 수다. 양수는 오차 또는 지연 증가를 뜻한다.
  지표마다 결측 쌍을 따로 제외한다. 유효한 쌍이 없으면 통계는 비우고 `_n`은 0으로 둔다.
  0% 행의 유효한 값은 자기 자신과 비교해 차이가 0이다.
- [평가기](../../detection/evaluate.py)는 공격 구간 안에서 새로 시작한 경보만 탐지로 센다.
  공격 전 오경보가 계속된 경우 새 경보가 없으면 미탐이고 지연은 비지만, 경보가 켜진 분의
  복원 MAE는 계산될 수 있다. 따라서 같은 조건에서도 두 지표의 유효 쌍 수가 다를 수 있다.
- `python -m pytest network/experiments/tests -q`로 조건과 집계, 실행 제한을 확인한다.
  `python -m pytest network/tests/test_loss_replay.py -q`는 CI에서 실제 모델 보정과 다섯 손실률을 검증한다.

## YAML 시나리오와 탐지 평가

Python 3.12 이상과 Mosquitto 2.x가 필요하다. 저장소에 포함된 에뮬레이터, 탐지기와 게이트웨이 검증 모듈을 사용한다. 아래 명령을 저장소 루트에서 실행한다.

```sh
python -m pip install -r emulator/requirements.txt -r detection/requirements.txt -r network/experiments/requirements.txt
python -m network.experiments scenario network/experiments/example.yaml --output network/experiments/results/run01
```

기존 결과를 덮어쓰지 않으므로 매번 새 출력 디렉터리를 지정한다. 기본 동작은 냉장고 인덱스별로 `detection calibrate --sim N --quick`을 한 번 실행해 임시 모델을 학습하는 것이다. 직접 학습한 모델을 재사용하려면 `--models`로 fr01.joblib, fr02.joblib 등이 들어 있는 디렉터리를 지정한다. 출처를 신뢰할 수 없는 모델은 불러오지 않는다.

### 설정

- [example.yaml](example.yaml)은 냉장고 두 대를 330분 동안 재생한다. fr01에만 250분부터 80분간 온도 편차가 있고 fr02는 정상 대조군이다. `attack`을 생략하거나 null로 두면 모두 정상이다. 지원하는 합성 센서 조건은 offset, spike, drift, multi, missing이다. at과 length는 시작 후 경과 분과 지속 분이다. length 생략 시 남은 구간을 쓴다.
- fridges는 1~8, minutes는 양의 정수, start는 시간대가 있는 분 경계다. UTC로 정규화한다. 에뮬레이터의 실제 시드는 첫 냉장고부터 seed에 1000씩 더한다. repeat 횟수만큼 같은 조건으로 각각 새 브로커와 임시 키를 사용한다. timeout은 회차당 제한 시간(초)이다. 모델 학습은 대당 최소 300초의 제한 시간을 별도로 둔다.
- measurements에서 evaluate, observe, verdict 중 출력할 항목을 고른다. speed는 0이고 시계는 message다. injection은 비워 둔 예약 필드다. 외부 명령이나 대상 주소는 허용하지 않는다.
- 127.0.0.1에만 바인딩한 임시 Mosquitto에서 평가기가 구독 승인을 받고 냉장고별 탐지기의 온라인 상태를 확인한 다음 발행을 시작한다. 탐지기는 전력·환경만 구독한다. 평가기는 게이트웨이의 verify로 검증을 통과한 gt·det 메시지만 #25의 from_messages와 evaluate에 넘긴다. 모든 노드의 종료 상태까지 기다리며 정답과 추정값의 분 구간이 불완전하면 평가를 중단한다.

### 출력

결과가 없는 회차는 건너뛴다. 각 CSV는 첫 결과가 있을 때 헤더와 함께 생성한다. 냉장고나 회차마다 열이 다르면 처음 등장한 순서대로 열을 추가하고 해당 값이 없는 칸은 비워 둔다.

| 항목 | 파일 | 기준 |
| --- | --- | --- |
| evaluate | impairment_episodes.csv | #24 설계 6.1절과 #25의 에피소드·요약 필드. 정상 및 missing은 detected가 비어 있고 결측 복원은 missing_MAE로 표시한다. start_min은 epoch 분이다. |
| observe | overhead_metrics.csv | #29 Observations로 토픽별 크기와 중복·누락을 계산한다. 연결 시간은 평가기 한 연결의 값이 반복된다. |
| verdict | verdict.csv | 게이트웨이 검증 결과를 회차별 임시 SQLite에 기록하고 #29 verdicts로 집계한다. 실제 Compose 수집기나 InfluxDB는 기동하지 않는다. |

msg_received_ratio는 전력·환경 ok 건수를 예상 건수(분당 12건)로 나눈 값이다. rmse_est는 분별 실제 온도 평균과 추정값의 전체 기간 RMSE다. MAE 두 열은 #25가 계산한 경보 활성 구간 기준이다. loss_pct·delay_ms·jitter_ms의 0은 무주입 설정값이다. 가속 재생에서는 신선도 검사를 생략하므로 지연, stale_ratio와 late_ratio는 비워 둔다. 전송선 바이트와 ESP32 측정치도 비워 둔다.

테스트는 `python -m pytest network/tests network/experiments/tests -q`로 실행한다. `BFT_NETWORK_LIVE=1`로 기본 브로커 시험을 켜고, `BFT_SCENARIO_MODELS`를 직접 학습한 fr01.joblib와 fr02.joblib의 디렉터리로 지정하면 실제 2대 시나리오까지 확인한다.

## 기본 측정 모드

에뮬레이터 한 대가 정상 표본을 보내면 #29의 `network observe`가 전력과 환경 토픽의 연결 시간, 페이로드 크기, 봉투 오버헤드와 표본 수를 측정한다. 실험마다 새 브로커를 127.0.0.1의 임시 포트에서만 실행한다. 외부 브로커 주소나 추가 실행 명령은 받지 않는다.

## 준비 및 실행

Python 3.12 이상, Mosquitto 2.x, `emulator/` 및 `simulation/`이 필요하다. Mosquitto가 PATH에 없으면 환경변수 `MOSQUITTO_BIN`에 실행 파일 경로를 넣는다. 아래 명령은 저장소 루트에서 실행한다.

```sh
python -m pip install -r network/requirements.txt -r emulator/requirements.txt
python -m network.experiments --minutes 2 --repeat 2 --seed 2026 --start 2026-12-20T00:00:00Z > baseline.csv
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
