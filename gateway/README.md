# 격리망 테스트베드 게이트웨이

실제 혈액 보관 장비에는 연결하지 않는다. 아래 명령은 모두 gateway/에서 실행한다.
Python 3.12 이상과 Linux 컨테이너를 실행할 수 있는 Docker Compose v2가 필요하다.

## 시작

**실물 ESP32 노드를 연결하는 게이트웨이는 Linux PC를 쓴다.** ESP32는 표준 NTP 포트인
UDP 123으로 요청하는데, Windows에서는 시간 서비스(`W32Time`)가 이 포트를 선점할 수 있다.
Windows에서 에뮬레이터로 개발·시험할 때만 [대체 포트 설정](#windows에서-udp-123이-이미-사용-중일-때)을 사용한다.

Linux 게이트웨이에서 Compose를 처음 기동하기 전에 다음 두 명령을 실행한다.

```sh
sudo ss -lunp 'sport = :123'
docker version --format '{{.Server.Version}}'
```

UDP 123을 사용하는 프로세스가 표시되면 포트 충돌을 해소한 뒤 진행한다.
[네트워크 설정](#네트워크-설정)에 따라 Docker Engine 서버 버전이 28.0.0 이상인지 확인한다.
실물 게이트웨이에서는 `NTP_PORT`를 기본값 123으로 유지한다.

**인터넷이 없는 망에서는 전원을 켤 때마다 컨테이너와 노드보다 먼저 호스트 시각을 확인한다.**
Raspberry Pi 4처럼 전원이 꺼진 동안 시계를 유지하지 못하는 환경에서는
`date -u`와 `timedatectl status`의 UTC 시각을 신뢰할 수 있는 별도 시계와 대조한다.
오차가 있으면 호스트 시각을 먼저 바로잡고 다시 확인한다. chrony의 `-x` 모드는 호스트 시각을 고치지 않는다.
기동 후에는 아래 [시간 동기화](#시간-동기화) 절차로 격리망에서도 확인한다.
기존 설치에 `certs/generated/ca.key`가 있으면 시작 전에 [CA 키 이전](certs/README.md#기존-ca-키-이전)을 마친다.

```sh
python -m pip install -r requirements.txt
python tools/init_env.py
docker compose config --quiet
docker compose up --build -d
docker compose logs -f collector
```

초기 설정은 한 번만 생성한다. .env.example에서 빈 값을 각각 독립된 32바이트
난수의 hex로 채우며 기존 .env를 덮어쓰지 않는다. 예시는 SITE=lab01, FRIDGES=fr01,fr02 두 대다.
각 냉장고에 대해 pwr, env, det, gt의 MQTT 비밀번호와 HMAC 키를 각각 설정한다.
예를 들어 fr01-pwr 계정은 MQTT_FR01_PWR와 BFT_KEY_LAB01_FR01_PWR를 사용한다.
기존 .env는 FRIDGE를 FRIDGES로 바꾸고 MQTT_PWR 등 노드 비밀번호 변수에
냉장고 ID를 넣는다. collector, eval, dashboard는 사이트 공용 계정이다. 다른 노드에는 해당 계정과 해당 노드 키만 전달한다.
InfluxDB 초기 설정은 빈 볼륨에만 적용된다. .env, influx-secrets/와 볼륨을 함께 보존한다.

## 재부팅 후 자동 시작

부팅 시 Docker가 실행되도록 `sudo systemctl enable docker`를 실행한다. 기존 배포는 기존과 같은 Compose 옵션으로 `docker compose up -d`를 한 번 다시 실행해야 적용된다.

PC나 Docker가 재시작되면 broker, influx, collector, chrony가 자동으로 시작된다. `docker compose stop`으로 직접 멈추거나 `docker compose down`으로 제거한 서비스는 자동으로 시작되지 않는다. 설정 오류로 시작에 실패하면 재시작이 반복되므로 `docker compose ps`와 `docker compose logs`로 상태와 원인을 확인한다.

## InfluxDB 초기화와 토큰 분리

신규 환경에서는 위 시작 명령으로 필요한 파일이 만들어진다. `tools/init_env.py`가
관리자 비밀번호와 토큰을 별도 파일로 생성한다. Compose의 influx가 이를 초기 설정에
사용하고, 일회성 buckets가 bft 조직에 tele와 gt를 준비한 뒤
[InfluxDB 권한 API](https://docs.influxdata.com/influxdb/v2/admin/tokens/create-token/)로
두 버킷에 한정된 권한을 발급한다. 파일은 아래와 같이 분리한다.

| gateway/ 아래 경로 | 사용처 | 권한 |
| --- | --- | --- |
| `influx-secrets/admin/password`, `influx-secrets/admin/token` | influx·buckets 초기화 | 관리자 |
| `influx-secrets/write/.env` | collector의 `INFLUX_WRITE_TOKEN` | tele·gt 쓰기 |
| `influx-secrets/read/.env` | export·evaluate의 `INFLUX_READ_TOKEN` | tele·gt 읽기 |

수집기에는 write 디렉터리만 읽기 전용으로 연결한다. 관리자로 대체해 쓰지 않는다.
조회 프로세스에는 read/.env만 전달한다. 탐지기의 변수명 지원은 별도 변경이다.
그 전에는 조회 프로세스에 한해서 읽기 전용 값을 기존 변수명 `INFLUX_TOKEN`에 연결한다.
gt에 접근하면 안 되는 대시보드는 별도의 tele 전용 읽기 토큰을 계속 사용한다.
이 토큰을 처음 발급할 때 필요한 관리자 토큰 위치도 `influx-secrets/admin/token`으로 바뀐다.

### 기존 DB 전환

기존 .env와 DB를 안전하게 백업한 뒤 같은 Compose 프로젝트에서 다음을 실행한다.
볼륨은 유지한다. 이미 새 방식으로 초기화한 환경에는 실행하지 않는다.

```sh
python -m pip install -r requirements.txt
docker compose down
python tools/init_env.py --migrate-influx
docker compose up -d --build
docker compose ps -a
```

전환 명령은 기존 .env의 `INFLUX_PASSWORD`, `INFLUX_TOKEN` 값을 관리자 파일로
옮기고 두 항목만 .env에서 제거한다. 기존 관리자 권한 자체를 폐기하거나 교체하지는 않는다.
기존 프로그램과 백업에 남은 사본을 점검한다. `influx-secrets/`가 이미 있으면 덮어쓰지 않는다.
이 디렉터리는 버전 관리에서 제외하며 호스트에서도 초기화 담당자만 접근하도록 권한을 제한한다.

buckets는 재실행 시 저장한 권한 ID, 활성 상태, 값, 버킷별 권한을 InfluxDB 2.7.11에서
대조한다. 불일치 시 시작을 중단한다. DB 볼륨과 파일을 같은 백업에서 복원한다.
권한 교체 시 기존 권한을 관리자 화면에서 폐기하고 해당 역할의 .env만 안전하게 옮긴 뒤
`docker compose run --rm buckets`로 다시 발급한다. 쓰기 토큰을 바꾸면
`docker compose up -d --force-recreate collector`로 수집기를 재생성한다.
읽기 토큰을 바꾸면 평가 프로세스의 사본도 갱신한다.

## 네트워크 설정
> [!WARNING]
> 평문 MQTT 포트(1883)를 `127.0.0.1`에 바인딩해 호스트에서만 접근하도록 하려면 **Docker Engine 28.0.0 이상**이 필요하다.
> `docker version --format '{{.Server.Version}}'`으로 서버 버전을 확인한다.
> [Docker 공식 문서](https://docs.docker.com/engine/network/port-publishing/#publishing-ports)에 따르면
> 28.0.0 미만에서는 같은 L2 네트워크의 다른 장비도 `127.0.0.1`에 공개한 포트에 접근할 수 있다.
> 이 경우 [격리망에서 8883만 열기](#격리망에서-8883만-열기)에 따라 `compose.tls.yaml`을 적용해 1883을 닫는다.

기본 구성에서는 `BIND_IP`를 바꿔도 호스트의 평문 MQTT 포트는 항상 `127.0.0.1:1883`이다.
같은 호스트의 에뮬레이터와 탐지기는 기존처럼 이 주소로 연결한다. 격리망에서는 최초 기동 전에
gateway/.env의 `BIND_IP`를 게이트웨이의 격리망 IPv4 주소로 지정하고 NTP_NET과 방화벽을 확인한다.
주소를 지정하지 않으면 `BIND_IP`도 `127.0.0.1`이다.

| 적용 파일 | 호스트의 1883 | 호스트의 8883 | Compose 내부 수집 |
| --- | --- | --- | --- |
| `compose.yaml` | 127.0.0.1 | BIND_IP | broker:1883 |
| 기본 + `compose.plain.yaml` (EXP-C) | BIND_IP | BIND_IP | broker:1883 |
| 기본 + `compose.tls.yaml` | 닫힘 | BIND_IP | broker:8883 (TLS) |

두 추가 파일은 [`!override`를 지원하는 Compose](https://docs.docker.com/reference/compose-file/merge/#replace-value)에서
하나씩만 적용한다. 기존 배포는 새 설정으로 `docker compose up -d --build`를 실행해 포트 매핑을 갱신한다.
외부 노드는 8883/TLS와 `certs/generated/ca.crt`를 사용한다. 최초 기동 시 네트워크를 끈 일회성
`cert-init`이 CA와 서버 인증서를 만들고 종료한다. CA 개인키는 브로커에 마운트하지 않는다.
브로커는 시작할 때 인증서 체인과 만료일을 검사한다. 매월 [인증서 점검](certs/README.md)을 수행하고
서버 인증서 만료 30일 전 또는 BIND_IP 변경 시 같은 CA로 갱신한다.

### 격리망에서 8883만 열기

브로커 내부의 평문 리스너도 끄려면 다음 설정을 사용한다. 재생성할 때도 같은 설정을 유지한다.
예시의 10.42.0.1은 실제 BIND_IP로 바꾼다.

```sh
export COMPOSE_FILE=compose.yaml:compose.tls.yaml
export MQTT_CA=certs/generated/ca.crt
export MQTT_HOST=10.42.0.1
docker compose config --quiet
docker compose up -d --build
docker compose ps broker
LIVE=1 python -m pytest -q tests
```

Windows PowerShell에서는 `$env:COMPOSE_FILE='compose.yaml;compose.tls.yaml'`,
`$env:MQTT_CA='certs/generated/ca.crt'`, `$env:MQTT_HOST='10.42.0.1'`을 설정한다.
호스트 도구의 MQTT_CA는 공개 CA 경로다. 별도 클라이언트도
8883과 이 CA를 사용하고 인증서에 포함된 이름 또는 IP로 접속해야 한다.

추가 설정은 1883 호스트 매핑을 제거하고 브로커 내부에서도 1883을 열지 않는다.
수집기는 전용 볼륨에 복사된 공개 CA로 broker를 검증한다. TLS 연결에 실패하면 평문으로
재시도하지 않는다. LIVE 검사는 내부·외부 1883 연결 거부와 8883 ACL, 표본 저장을 확인한다.

### EXP-C에서만 격리망 평문 열기

격리된 실험망에서만 사용한다. 평문에서는 MQTT 비밀번호가 노출될 수 있으므로 실험 전용 계정을 쓴다.
먼저 `BIND_IP`가 해당 인터페이스 주소인지 확인한다. TLS 전용 설정을 사용했다면 셸과 .env에서
`COMPOSE_FILE`, `MQTT_CA`, `MQTT_HOST`를 해제한다. 아래 명령은 추가 파일을 명시해 실행한다.

```sh
docker compose -f compose.yaml -f compose.plain.yaml config --quiet
docker compose -f compose.yaml -f compose.plain.yaml up -d --build
docker compose -f compose.yaml -f compose.plain.yaml port broker 1883
```

출력이 `10.42.0.1:1883`처럼 지정한 격리망 주소인지 확인한 뒤 같은 주소의 1883과 8883을 비교한다.
호스트 발행기에서 평문을 시험할 때도 `MQTT_HOST`를 이 주소로 설정한다. 실험 후에는 해당 변수를
해제하고 다음 명령으로 기본 구성을 다시 적용한다. 셸을 닫아도 이미 열린 포트는 그대로 남는다.

```sh
docker compose -f compose.yaml up -d
docker compose -f compose.yaml port broker 1883
```

`127.0.0.1:1883`으로 돌아왔는지 확인한다. TLS 전용으로 운영하던 환경은 위의 TLS 전용 절차로 복귀한다.

### 시간 동기화

chrony는 UDP 123에서 호스트 시계를 로컬 기준(stratum 10)으로 제공한다.
-x 옵션으로 호스트 시계를 수정하지 않는다. 호스트 시각을 먼저 확인한 다음
격리망 클라이언트에서 `chronyd -Q -t 10 'server 10.42.0.1 iburst'`로 확인한다.
기본 루프백 바인딩에서만 Docker 브리지 게이트웨이의 전달 요청도 허용한다.
예시 주소는 실제 게이트웨이 주소로 교체한다. 호스트 NTP 서비스와 포트가 겹치지 않아야 한다.

#### Windows에서 UDP 123이 이미 사용 중일 때

Windows 시간 서비스(`W32Time`)가 UDP 123을 사용하면 Docker Desktop에서
`ports are not available` 오류로 chrony가 시작되지 않고 수집기도 `Created` 상태에 머물 수 있다.
Windows에서 에뮬레이터로 개발·시험할 때만 `gateway/.env`에 `NTP_PORT=11123`을 설정하고
`gateway/`에서 다시 기동한다.
호스트의 공개 포트만 바뀐다. 기본값과 컨테이너 내부 포트는 UDP 123이다.

```powershell
docker compose up -d
docker compose port --protocol udp chrony 123
$env:LIVE = '1'
python -m pytest -q tests/test_live.py::test_chrony
```

실물 ESP32는 대체 포트로 요청하지 않는다. 실물 노드를 연결할 때는 [Linux 기동 전 점검](#시작)을 따른다.

## 저장 공간 점검

기본 설정은 SQLite `verdict`와 InfluxDB의 `tele`·`gt` 원본을 기간에 따라 자동 삭제하지 않는다.
매 실험 전후와 장기 운전 중 매주 다음 명령으로 두 볼륨의 사용량과 남은 공간을 기록한다.

```sh
docker compose exec collector sh -c 'du -sh /app/state; df -h /app/state'
docker compose exec influx sh -c 'du -sh /var/lib/influxdb2; df -h /var/lib/influxdb2'
docker compose exec collector python -c "import sqlite3; print(sqlite3.connect('file:state/gateway.db?mode=ro', uri=True).execute('SELECT count(*) FROM verdict').fetchone()[0])"
```

직전 점검 이후 증가량으로 다음 실험에 필요한 여유 공간을 추정한다. 부족하면 새 실험을 보류하고
원본을 백업·검증한 뒤 저장 공간을 늘린다. 두 볼륨이 같은 디스크에 있으면 남은 공간을 중복 합산하지 않는다.

## 계정과 수집

Mosquitto Dynamic Security의 기본 정책은 거부다. 실제 토픽 앞에는
`bft/v1/{site}/{fridge}/`가 붙는다. 구독은 아래 개별 토픽을 정확히 지정한다.

| 계정 | 발행 | 구독 |
| --- | --- | --- |
| {fridge}-pwr, {fridge}-env, {fridge}-gt | 각자 tele, status | 없음 |
| {fridge}-det | det/est, det/alarm, det/status | pwr 및 env의 tele, status |
| collector | 없음 | pwr, env, gt의 tele 및 det/est, det/alarm |
| eval | 없음 | gt/tele, det/est, det/alarm |
| dashboard | 없음 | pwr/status, env/status, det/status, det/alarm |

각 계정은 아래 MQTT client ID로만 접속할 수 있다. 다른 계정의 ID를 쓰면 연결을 거부한다.
기존 배포에는 `docker compose up -d --build --force-recreate broker`로 정책을 적용한다.
브로커 재생성 전에 전송과 대기 표본 처리를 마친다.

| 계정 | client ID |
| --- | --- |
| {fridge}-pwr, {fridge}-env | `{site}-{fridge}-pwr`, `{site}-{fridge}-env` |
| {fridge}-gt | `emu-{site}-{fridge}-gt` |
| {fridge}-det | `det-{site}-{fridge}` |
| collector | `gateway` |
| dashboard | `bft-dashboard-bridge` |
| eval | `eval` |

같은 계정과 ID로 다시 접속하면 앞선 연결이 끊긴다. 실제 노드, 에뮬레이터, 시험 발행기를
같은 계정으로 동시에 실행하지 않는다. 에뮬레이터의 pwr·env도 위 ID를 사용해야 한다.
기존 `emu-` 접두어가 붙은 pwr·env와 임의 ID 도구의 전환은 [#135](https://github.com/Jakpae/blood-fridge-testbed/issues/135)를 참고한다.

dashboard는 위 개별 토픽 외에 `bft/v1/+/+/+/status`와 `bft/v1/+/+/det/alarm`도 구독할 수 있다.
실제 수신은 SITE와 FRIDGES에 등록한 냉장고의 네 토픽으로 제한한다. gt/status도 전달하지 않는다.
gt 개별 토픽, tele, det/est 구독과 모든 발행은 거부한다.

새 환경은 초기화 도구가 MQTT_DASHBOARD를 생성한다. 기존 환경은 gateway/.env에
독립적으로 생성한 난수 비밀번호를 MQTT_DASHBOARD로 추가한 뒤
`docker compose up -d --build --force-recreate broker`로 적용한다. 대시보드에는
`MQTT_USERNAME=dashboard`와 같은 MQTT_DASHBOARD 값만 MQTT 인증 정보로 전달한다.
브로커 기동 시 값이 없거나 비어 있으면 계정 설정을 중단한다.

collector는 저장 목적으로만 gt를 수신한다. 탐지기에는 해당 냉장고의 {fridge}-det 계정만 준다.
서명 없는 status는 수집하지 않는다. `CLOCK=wall`에서는 서명과 순번을 확인한 뒤
[규약 v1.7](../docs/interfaces.md)에 따라 수신 시각과 메시지의 `ts` 차이로 판정한다.

| 수신 시각 − ts | pwr·env·gt의 tele | det/est | det/alarm |
| --- | --- | --- | --- |
| −5초 미만 | future | future | future |
| −5초 이상 30초 이하 | ok | ok | ok |
| 30초 초과 3600초 이하 | late | stale | late |
| 3600초 초과 24시간 이하 | stale | stale | late |
| 24시간 초과 | stale | stale | stale |

늦게 도착한 경보는 원래 `ts` 시각의 기록이다. 이미 끝난 경보일 수 있다.

가속 실험에서는 .env에 `CLOCK=message`를 설정해 시각 검사만 생략한다. 이때는 late가 발생하지 않는다.

InfluxDB 2는 센서별로 다른 측정 필드를 고정 테이블 마이그레이션 없이 저장하고
시간 구간을 Flux로 조회할 수 있어 선택했다. 127.0.0.1:8086의 조직 bft, 버킷 tele에서
measurement는 tele, est, alarm이며 태그는 id다. 시각은 ts(ms), 필드는 boot, seq와
v_ 접두사가 붙은 값이다. null은 생략하고 scores 객체는 JSON 문자열로 저장한다.
late도 원래 버킷과 measurement에 저장하며 불리언 필드 `late=true`를 추가한다.
ok에는 이 필드가 없다. gt/tele는 기존처럼 gt 버킷에만 저장한다.
같은 measurement, id, 밀리초의 값은 InfluxDB에서 한 점으로 합쳐진다.

모든 판정은 collector-state 볼륨의 SQLite verdict에 남긴다.
received(ms), topic, code 외에 id, boot, seq, ts와 MQTT 원본 바이트의 SHA-256
(payload_sha256)을 기록한다. 해석할 수 없는 필드는 NULL이며 거부된 메시지의
필드는 인증되지 않았을 수 있다. ok와 late는 판정, counters의 마지막 (boot, seq),
pending의 전송 대기 표본을 한 트랜잭션으로 저장한다. 같은 표본이 재시작 전후에 다시 오면 replay다.
pending.late에는 수신 당시의 판정을 보존하므로 DB 전송이 늦어져도 재판정하지 않는다.
업그레이드 시 기존 대기 행은 모두 ok이므로 late 열을 0으로 초기화한다. 과거 verdict는 변경하지 않는다.
별도 스레드가 rowid 순서로 기본 최대 500행씩 가져온다.
.env의 INFLUX_BATCH_SIZE로 한 번에 가져올 행 수를 1~5000 범위에서 조정할 수 있다.
대기열이 비었을 때 다음 전송 확인 주기는 INFLUX_POLL_MS로 정한다(기본 100 ms, 1~60000 ms).
밀린 행이 있으면 주기를 기다리지 않고 다음 묶음을 바로 처리한다. 설정을 바꾼 뒤에는
`docker compose up -d --force-recreate collector`로 수집기를 다시 만든다.
버킷별로 순서를 유지하며 줄바꿈으로 연결해 한 번에 전송하고 성공한 행만 지운다.
설정한 행 수가 찰 때까지 기다리지 않는다. 400 응답을 받은 묶음만 전부 한 건씩 다시 보낸다.
413·422는 묶음을 반으로 나눠 재시도하며 한 건으로도 거부된 행만 보류한다.
401은 토큰 인증, 403은 버킷 쓰기 권한을 확인하도록 상태 코드와 버킷을 로그에 남긴다.
이때 행은 대기 상태로 유지한다. 토큰을 교체했다면 수집기 컨테이너를 다시 생성한다.
DB 중단 중에도 수신은 계속하며 1, 2, 4, 8초 이후 최대 10초 간격으로 재시도한다.
재시작해도 수신 시점의 판정을 유지한다. 쓰기 직후 중단되면 같은 점을 다시 쓸 수 있다.
디스크 여유와 `SELECT failed,count(*) FROM pending GROUP BY failed`를 확인한다.
NULL은 대기 중, -1은 값 변환 실패, 400·413·422는 DB의 형식·크기 오류로 보류된 행이다.
원인을 해결한 뒤 해당 행의 failed를 NULL로 바꾸면 재시도한다.

Compose의 buckets 서비스가 기존 볼륨에서도 gt 버킷을 확인하고 없으면 생성한다.
새 gt/tele은 gt 버킷의 tele measurement에만 쓴다. 과거 tele 데이터는 자동 이전하지 않는다.
평가용 계정에만 gt 읽기를 허용하고 대시보드에는 tele 전용 읽기 토큰을 부여한다.

```sh
docker compose exec collector python -c "import sqlite3; print(sqlite3.connect('state/gateway.db').execute('select code,count(*) from verdict group by code').fetchall())"
docker compose restart collector
docker compose down
```

## 검증

```sh
python -m pytest -q tests/test_integrity.py
docker compose up -d
docker compose ps
python -m tools.publish --fridge fr01
LIVE=1 python -m pytest -q
```

PowerShell에서는 `$env:LIVE='1'` 설정 후 `python -m pytest -q`를 실행한다.
브로커와 DB 및 수집기가 준비된 후 실행한다. 기본 구성에서는 BIND_IP를 바꿔도 호스트 발행기의
MQTT_HOST는 127.0.0.1로 둔다. ACL 시험은 8883에 BIND_IP를 사용한다.
발행기는 10초 간격으로 env 표본 3건을 보낸다.
통합 테스트는 양쪽 포트에서 det의 구독·발행 권한을 확인하고 새 env 표본을
발행해 같은 밀리초의 온도를 DB에서 조회한다. `NTP_PORT`(기본 UDP 123)의 NTP 응답과 시각도 검사한다. 테스트용 boot는 state/test_boot_{fridge}에
보존된다. 동일 ID의 에뮬레이터와 카운터가 충돌하지 않도록 별도 실험 환경에서 실행한다.

전용 테스트 프로젝트에서만 LIVE와 LIVE_OUTAGE를 모두 1로 설정하고 같은 Compose
프로젝트 이름으로 `python -m pytest -q`를 실행한다. gt 표본을 두 버킷에서 대조하고
InfluxDB를 실제로 중지한 동안 보낸 네 표본을 31초 이상 지난 뒤 재기동해 모두 조회한다.

## 브로커 재시작

지속 세션과 대기 중인 QoS 1 메시지는 `broker-data`에 저장한다. 새 실험 전에
[저장 범위와 브로커 볼륨만 초기화하는 방법](broker/README.md#재시작과-초기화)을 확인한다.
