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
- 기본 포트는 1883이다. `--cafile`에 CA 인증서를 주면 TLS와 기본 포트 8883을 사용한다. 인증서는 대상 IP와 일치해야 한다. 인증이 필요한 경우 두 토픽을 읽을 수 있는 계정을 `--username`으로 주고 비밀번호는 환경변수 `BFT_OBSERVER_PASSWORD`에 둔다.
- `observe`는 `--site`와 계정 이름으로 [게이트웨이의 고정 client ID](../gateway/README.md#계정과-수집)를 선택한다. 익명 연결과 별도 시험 브로커의 사용자 정의 계정은 자동 ID를 유지한다. `eval`과 `dashboard`에는 두 tele 토픽의 구독 권한이 없다. 격리된 시험 환경에서 해당 탐지기를 중지한 뒤 `--username fr01-det --fridge fr01`처럼 사용한다. 같은 ID를 쓰면 기존 연결이 끊기므로 운용 중인 계정을 사용하지 않는다.
- `observe --username collector`는 MQTT 연결 전에 종료 코드 2로 거부한다. 관측기가 수집기의 대기 표본을 대신 받으면 해당 표본이 DB에 저장되지 않기 때문이다.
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

`replay_duplicate`는 조회 구간 내 같은 토픽에서 동일한 `payload_sha256`이 앞서 나온 `replay` 건수다. 수신 시각이 같으면 저장 순서로 비교한다. 해시가 없는 `replay`는 `replay_hash_unknown`으로 센다. 둘 다 `replay`에 포함되며 전체 건수에 다시 더하지 않는다. 해시만으로 정상 재전송과 의도적인 재전송을 구별할 수 없다.

두 명령 모두 실제 실험에 맞춰 `--clock`을 지정한다.

- `wall`은 수신 시각에서 구간 시작 시각 ts를 뺀 값의 평균·중앙값·p95·p99·최댓값을 ms로 출력한다. 백분위수는 순위 올림 방식이다. 이 시간에는 수집 구간과 시계 오차도 포함된다. observe는 구독자 시각을 쓰고 verdict는 게이트웨이의 `received`를 쓴다. DB에서는 서명과 순번 검사를 통과한 `ok`, `late`, `stale`, `future` 중 ts가 정수인 행을 시간 통계에 포함한다. 연결 복구 후 밀린 표본의 지연도 이 통계에 반영된다.
- `message`는 `--speed 0` 등 가속 실험용이다. 시뮬레이션 시각과 실제 수신 시각을 비교하지 않고 시간차와 `late_ratio`, `stale_ratio`를 비워 둔다. 저장된 코드별 건수는 그대로 출력한다.

## 테스트

```sh
python -m pip install -r network/requirements.txt
python -m pytest network/tests -q
```

실제 브로커 통합 시험은 에뮬레이터와 그 의존성, Mosquitto 2.x를 설치한 뒤 환경변수 `BFT_NETWORK_LIVE=1`을 설정하고 같은 테스트를 실행한다. 실행 파일이 PATH에 없으면 `MOSQUITTO_BIN`도 설정한다. 임시 포트와 임시 키로 로컬에서 24건을 확인한다. 외부 대상 차단 시험은 MQTT 클라이언트 생성을 모의 처리하므로 외부 접속이 발생하지 않는다.

---

# 공격·손상 주입 (Claude 담당: `attacks/`, `impair/`)

이 두 폴더는 **방어 검증용**이다. 게이트웨이 수집기가 조작된 메시지를 올바른 verdict로 막는지, 통신 손상이 탐지·복원에 어떤 영향을 주는지 확인한다. 실제 혈액 보관 장비 프로토콜은 다루지 않고, 이 테스트베드의 MQTT 규약(`docs/interfaces.md`)만 대상으로 한다 (AGENTS.md 2-6).

## `attacks/` — MQTT 공격 주입

격리망 브로커에 조작된 봉투를 발행해 게이트웨이의 무결성 검사(규약 6장)를 시험한다. 공격자는 실제 HMAC 키를 모른다고 가정한다. 예외는 시계 조작 계열(`--clock-skew`)로, 공격자가 아니라 **시계가 틀어진 정상 노드**를 모사하므로 시험 환경의 노드 키를 쓴다.

```sh
python -m network.attacks --host localhost --port 1883 --site lab01 --fridge fr01
python -m network.attacks --dry-run          # 보낼 공격 목록만 출력(연결·발행 없음)
python -m network.attacks --clock-skew --keys-file .env   # 시계 조작 계열 포함 (에뮬레이터 키 파일)
python -m network.attacks --tls --cafile gateway/certs/generated/ca.crt   # 8883 전용 게이트웨이(compose.tls.yaml)
```

| 공격 | 기대 verdict | 방법 |
| --- | --- | --- |
| `no_signature` | `auth_fail` | 서명 자리를 빈 문자열로 둔다 |
| `forged_signature` | `auth_fail` | 가짜 키로 서명한다 |
| `unknown_node` | `unknown_node` | 키 목록에 없는 노드 ID로 보낸다 |
| `id_spoof` | `id_mismatch` | 한 노드 본문을 다른 노드 토픽으로 발행한다 |
| `replay`, `boot_rewind` | `replay` | 가로챈 정상 표본을 다시 보낸다 (`--capture-seconds`로 먼저 수집) |
| `stale_replay` | `stale` | 게이트웨이가 받지 못한 프레임을 3600초 넘게 지나 재전송한다. 이미 받은 프레임이면 `replay`로 먼저 막힌다. 명령줄 도구는 보내지 않고, 아래 EXP-A 실행기와 단위 시험에서 확인한다 |
| `no_tag` | `malformed` | `tag` 필드를 지운다 |
| `bad_json` | `malformed` | JSON으로 읽을 수 없는 페이로드를 보낸다 |
| `non_ascii_tag` | `auth_fail` | 비ASCII 문자 태그를 보낸다. 검증 함수가 예외로 멈추지 않는지 확인한다(#78) |
| `future_ts` | `future` | `--clock-skew`: 노드 시계가 10초 앞선 경우. 서명은 맞고 미래 허용(5초)에서 막힌다 |
| `past_stale` | `stale` | `--clock-skew`: 노드 시계가 1시간 넘게 뒤처진 경우 |

- **안전장치**: 대상은 `network/attacks/safety.py`의 `guard_target`이 `localhost`와 `10.42.0.0/24`로만 제한한다. 외부 주소와 호스트 이름은 MQTT 클라이언트를 만들기 전에 거부한다. 재전송 계열은 선에서 가로챈 봉투를 그대로 보낼 뿐, 키 없이 본문을 바꾸지 않는다.
- **TLS**: `--tls`는 `--cafile`과 함께 쓰고 기본 포트는 8883이다. 인증서와 접속 주소를 항상 검증하며, 끄는 옵션은 없다. TLS는 선로를 보호할 뿐이라 브로커 계정을 얻은 공격자의 위조 메시지는 그대로 들어온다. 이를 막는 것이 HMAC 검증이므로 판정 기대값은 평문과 같다.
- **계정과 client ID**: 게이트웨이는 계정마다 client ID를 하나로 정해 두고 다른 ID의 접속을 거부한다(#135). `--username`을 주면 그 계정의 ID를 자동으로 쓴다. 같은 계정의 노드가 접속해 있으면 그 연결이 끊기므로, 지금 쓰지 않는 계정으로 시험한다. ID 도용이 거부되는지 볼 때만 `--client-id`로 바꾼다.
- **시계 조작 계열**: NTP 위조처럼 노드 시계를 틀어지게 만든 상황을 모사한다. 키 없는 공격자는 `future`까지 가지 못하고 `auth_fail`에서 막힌다(서명 검사가 신선도 검사보다 먼저다). 거부된 메시지는 게이트웨이의 `(boot, seq)`를 갱신하지 않는다. 그래서 큰 `boot`를 써도 실제 노드의 다음 메시지에 영향이 없다. 운영 키에는 쓰지 않는다.
- 발행 뒤 실제 판정은 `python -m network verdict <gateway.db>`로 확인한다. 30초~1시간 지연은 거부가 아니라 `late` 수용임에 유의한다(규약 v1.2).

### EXP-A 반복 실험 (`campaign.py`, 실험 설계 5.1절)

127.0.0.1에만 묶은 임시 Mosquitto에서 공격을 회차마다 한 번씩 무작위 순서로 보내고, 그 사이에 정상 표본을 섞는다. 게이트웨이 역할의 구독자가 `gateway/collector/integrity.py`의 `verify()`로 판정하고, 수집기처럼 `ok`·`late`일 때만 `(boot, seq)`를 갱신한다. 정상 노드와 공격자는 서로 다른 MQTT 연결이며, 메시지를 하나 보내고 판정이 기록된 뒤 다음을 보낸다. 노드 키는 실행할 때마다 메모리에서 새로 만든다.

```sh
python -m network.attacks.campaign --output network/experiments/results/expa-20261222   # 공격별 100회, 정상 2,000건, 시드 1000부터
python -m network.attacks.campaign --output out --trials 5 --normal 40 --offline          # 브로커 없이 판정 논리만
```

| 시나리오 | 보내는 것 | 기대 판정 |
| --- | --- | --- |
| A-01 | `no_signature`, `no_tag`, `bad_json`, `non_ascii_tag` | `auth_fail`, `malformed` |
| A-02~A-04 | `forged_signature`, `id_spoof`, `unknown_node` | `auth_fail`, `id_mismatch`, `unknown_node` |
| A-05 | 게이트웨이가 방금 받은 정상 표본 재전송 | `replay` |
| A-06 | 노드가 재부팅해 새 `boot`로 보낸 뒤 이전 `boot`의 프레임 재전송 | `replay` |
| A-07 | 가로채 전달되지 않은 프레임을 3600초 넘게 지나 재전송 / 대조: 순서대로 60~120초 늦은 정상 프레임 | `stale` / `late` |
| A-08 | 시계가 틀어진 정상 노드 (`future_ts`, `past_stale`) | `future`, `stale` |
| A-10 | 정상 표본 | `ok` |

- 출력: `verdicts.csv`(메시지별 판정), `verdict_summary.csv`(공격별 건수, 일치율, Clopper-Pearson 양측 95% 하한, 판정 분포), `meta.json`. 기대와 다른 판정이 하나라도 있으면 종료 코드 1이다.
- 하지 않는 것: A-09(중간자 변조), A-03의 ACL 차단(익명 브로커라 계정이 없다), TLS(8883) 경로, 수집기 재시작 직후의 재전송, 순서가 뒤바뀐 늦은 표본(먼저 온 표본보다 `seq`가 작으면 `late`가 아니라 `replay`로 막힌다). 판정은 실제 Compose 수집기가 아니라 같은 `verify()`와 갱신 규칙으로 한다.
- 2026-12-22 결과(`main` 7360092, 공격별 100회, 정상 2,207건): 거부해야 할 12종(공격 10종, 시계가 틀어진 노드 2종)이 모두 100/100으로 기대한 판정에 막혔다. 대조인 `late_control`은 100/100이 `late`로 받아들여졌다. 정상 표본은 모두 `ok`였다. 3,507건에 4초 걸렸다. 검증 함수에는 무작위 요인이 없으므로 시험한 경로가 매번 같은 판정을 냈다는 뜻이다. `verdict_summary.csv`의 신뢰 하한을 모든 공격에 대한 차단율로 인용하지 않는다.

## `impair/` — `tc netem` 손상 주입

격리망 인터페이스에 손실·지연·지터를 준다. 시나리오는 YAML로 정의한다(`network/impair/scenarios/`).

```sh
python -m network.impair network/impair/scenarios/loss_05.yaml --interface bft0 --duration 60
python -m network.impair network/impair/scenarios/loss_05.yaml --dry-run   # 루트 없이 명령만 검사
```

- `scenarios/loss_00.yaml`~`loss_20.yaml`: 손실률 0·1·5·10·20% (실험 설계 B-09). `delay_freshness_edge.yaml`: 신선도 경계 부근 큰 지연 (B-06).
- **한계**: 손상은 `--interface`에서 나가는 방향에만 걸린다. 브로커에서 돌아오는 확인 응답(TCP ACK, PUBACK)은 손상되지 않는다. 손실은 패킷마다 독립이라 Wi-Fi처럼 몰리는 손실을 흉내 내지 않는다. MQTT는 TCP 위에 있어 잃은 패킷은 재전송되고, 결과는 유실이 아니라 지연으로 나타난다.
- **안전장치**: `network/impair/safety.py`의 `guard_interface`가 ① 시나리오의 `allow` 목록에 있는 이름만 받고, ② 물리·기본 인터페이스 이름(`eth0`, `wlan0` 등)과 ③ 기본 경로(인터넷) 인터페이스는 거부한다. 셸 특수문자가 든 이름도 막는다.
- 적용은 Linux에서 root(또는 `CAP_NET_ADMIN`)가 필요하다. 블록을 벗어나거나 `Ctrl+C`로 중단하면 원래 qdisc로 되돌린다. `--dry-run`은 루트 없이 적용·복원 명령을 검사한다.

## 테스트

```sh
python -m pip install -r network/requirements.txt -r network/impair/requirements.txt
python -m pytest network/attacks/tests network/impair/tests -q
```

공격 테스트는 게이트웨이의 `verify()`를 불러와 각 공격이 기대한 verdict로 막히는지 확인한다(없으면 건너뜀). 손상 테스트는 `tc`를 실행하지 않고 명령 생성·안전장치·적용/복원을 모의 실행(dry-run)으로 확인하므로 루트 권한이 필요 없다.
