# 격리망 MQTT 계측

실제 혈액 보관 장비에 연결하지 않는다. 테스트베드에서 발행한 전력·환경 표본의 크기와 도착 시각을 측정하고, 게이트웨이가 기록한 판정으로 `late`와 `stale` 비율을 계산한다. 모든 명령은 저장소 루트에서 Python 3.12 이상으로 실행한다.

## 로컬 2분 실험

```sh
python -m pip install -r network/requirements.txt -r emulator/requirements.txt
python -m emulator keygen --out .env
```

에뮬레이터는 #14가 포함된 작업 공간에서 사용한다. 기존 키 파일이 있으면 생성 단계를 생략한다. 아래 세 명령을 각각 다른 터미널에서 시작한다. 첫 번째는 로컬 전용 실험용 Mosquitto 2.x다. 두 번째에서 **구독 준비 완료**를 확인하고 세 번째를 실행한다.

```sh
mosquitto -p 18883
python -m network observe --port 18883 --clock message --seconds 60 --limit 24 > observation.csv
python -m emulator --broker 127.0.0.1 --port 18883 --keys-file .env --no-gt --speed 0 --duration-min 2
```

전력과 환경 토픽 각각 12건이 기대된다. 같은 브로커에 다른 발행자가 없는지 확인한다. `stopped_by`는 두 토픽 합계가 상한에 도달하면 `limit`, 구독 승인 이후 시간이 다 되면 `seconds`다. 기본 상한은 100,000건과 60초다. 결과 파일은 로컬에만 보관한다.

## 접속 범위와 측정값

- 기본 대상 `localhost`는 DNS 조회 없이 `127.0.0.1`로 고정한다. `--host`는 이 주소와 `::1`, `10.42.0.0/24`의 IPv4 리터럴만 받는다. 외부 주소와 다른 호스트 이름은 MQTT 클라이언트 생성 전에 거부한다.
- 기본 `--site lab01 --fridge fr01`에서 `bft/v1/lab01/fr01/pwr/tele`, `bft/v1/lab01/fr01/env/tele`만 QoS 1로 구독한다. retain 표본은 제외한다. 발행, 토픽 와일드카드, 원문 저장 기능은 없다.
- 기본 포트는 1883이다. `--cafile`에 CA 인증서를 주면 TLS와 기본 포트 8883을 사용한다. 인증서는 대상 IP와 일치해야 한다. 인증이 필요한 경우 두 토픽을 읽을 수 있는 별도 계정 이름을 `--username`으로 주고 비밀번호는 환경변수 `BFT_OBSERVER_PASSWORD`에 둔다. 대시보드 계정은 이 용도로 쓰지 않는다.
- `connect_ms`는 구독자 연결 시작부터 CONNACK까지의 시간이다. 한 연결의 값이 두 행에 반복된다. `sec_mode`는 v1 봉투와 구독 구간 TLS 설정에 따라 `hmac` 또는 `hmac_tls`로 표시한다. 관측기는 봉투 형식만 확인하며 서명 판정은 게이트웨이가 담당한다.
- `body_bytes_mean`은 원래 body 문자열의 평균 UTF-8 바이트 수, `payload_bytes_mean`은 MQTT 페이로드 평균, `envelope_bytes_mean`은 둘의 차이다. MQTT 헤더와 TCP·TLS 전송 바이트는 포함하지 않는다. 형식 오류는 `invalid`에만 센다.
- `duplicates`는 같은 토픽에서 (boot, seq)가 중복된 횟수다. `seq_missing_ratio`는 부팅별 최소~최대 순번 범위 길이의 합을 분모로, 그 안에서 관측되지 않은 순번 수를 분자로 쓴다. 순서가 뒤바뀐 표본도 반영한다. 양 끝 누락이나 TCP 재전송은 알 수 없으므로 패킷 손실률로 해석하지 않는다.

## 게이트웨이 판정과 지연

```sh
python -m network verdict /path/to/gateway.db --clock wall > verdict.csv
```

기본 Compose 구성은 호스트 경로 대신 `collector-state` 볼륨을 쓴다. 게이트웨이를 실행한 동일 프로젝트에서 다음과 같이 조회할 수 있다. 기존에 프로젝트 이름을 따로 지정했다면 같은 `-p` 옵션을 사용한다.

```sh
docker compose -f gateway/compose.yaml run --rm --no-deps -T -v "${PWD}/network:/app/network:ro" collector python -m network verdict /app/state/gateway.db --clock wall > verdict.csv
```

실제 수집기의 SQLite 경로를 지정한다. 실행별로 DB를 분리하거나 `--start-ms`와 `--stop-ms`로 UTC 수신 시각 범위 [시작, 종료)를 한정한다. 기본은 전체 기간이다. DB를 읽기 전용으로 열고 토픽별 판정 건수를 출력한다.

`late_ratio`와 `stale_ratio`는 각 토픽의 전체 판정 중 각각 지연 수용과 기한 초과 거부의 비율(0~1)이다. 앞선 검사에서 거부된 표본도 분모에 포함한다. 표본이 없으면 두 비율을 비워 둔다. 규약 v1.2에서 전력·환경 tele는 30초 초과 3600초 이하가 `late`, 3600초 초과가 `stale`이다. 이전 버전의 로그도 기록된 판정을 그대로 집계한다.

두 명령 모두 실제 실험에 맞춰 `--clock`을 지정한다.

- `wall`은 수신 시각에서 구간 시작 시각 ts를 뺀 값의 평균·중앙값·p95·p99를 ms로 출력한다. 백분위수는 순위 올림 방식이다. 이 시간에는 수집 구간과 시계 오차도 포함된다. observe는 구독자 시각을 쓰고 verdict는 게이트웨이의 `received`를 쓴다. DB에서는 서명과 순번 검사를 통과한 `ok`, `late`, `stale`, `future` 중 ts가 정수인 행을 시간 통계에 포함한다. 연결 복구 후 밀린 표본의 지연도 이 통계에 반영된다.
- `message`는 `--speed 0` 등 가속 실험용이다. 시뮬레이션 시각과 실제 수신 시각을 비교하지 않고 시간차와 `late_ratio`, `stale_ratio`를 비워 둔다. 저장된 코드별 건수는 그대로 출력한다.

## 테스트

```sh
python -m pip install -r network/requirements.txt
python -m pytest network/tests -q
```

실제 브로커 통합 시험은 에뮬레이터와 그 의존성, Mosquitto 2.x를 설치한 뒤 환경변수 `BFT_NETWORK_LIVE=1`을 설정하고 같은 테스트를 실행한다. 실행 파일이 PATH에 없으면 `MOSQUITTO_BIN`도 설정한다. 임시 포트와 임시 키로 로컬에서 24건을 확인한다. 외부 대상 차단 시험은 MQTT 클라이언트 생성을 모의 처리하므로 외부 접속이 발생하지 않는다.
