# `dashboard/` — 실시간 모니터링 대시보드 및 경보 알림

혈액 냉장고 센서 위변조 탐지·복원 테스트베드(이슈 #7)의 실시간 시각화 대시보드와 경보 알림 브리지이다.
기준 규약은 [`docs/interfaces.md`](../docs/interfaces.md)(v1.7)을 따르며, **정답 데이터(`gt` 버킷 및 `gt/#` 토픽)는 일절 조회·표시하지 않는다.**

## 1. 구현 방식 선택: Grafana 프로비저닝 + 경량 브리지

직접 웹 앱을 새로 작성하는 대신 **Grafana 코드형 프로비저닝(`datasources.yaml` + `blood-fridge-overview.json`) + Python 경량 브리지(`exporter.py`, `notifier.py`)**를 선택했다.

- **코드로 재현 가능한 대시보드**: 데이터소스와 대시보드 JSON을 git으로 버전 관리해 `docker compose up`만으로 동일 화면을 즉시 복원한다.
- **InfluxDB 2(Flux) 네이티브 연동**: 게이트웨이 수집기(`gateway/collector/main.py`)가 `tele` 버킷에 적재하는 `tele`, `est`, `alarm` 측정값을 별도 API 서버 없이 바로 질의한다.
- **역할 분리**: InfluxDB에 저장되지 않는 **MQTT `status`(retain/LWT)**와 **게이트웨이 SQLite `verdict` 테이블**만 경량 Python 브리지(`bridge`, 읽기 전용)가 Prometheus `/metrics`로 노출하고, `det/alarm` `start` 이벤트 알림(텔레그램·이메일)을 함께 담당한다.

```mermaid
flowchart LR
    INFLUX["InfluxDB 2 (gateway)<br/>bucket: tele (읽기 전용 토큰)<br/>※ gt 버킷 접근 불가"] -->|Flux| GRAFANA["Grafana (:3000)<br/>프로비저닝 대시보드"]
    SQLITE["collector-state 볼륨<br/>gateway.db (verdict, :ro)"] -->|읽기 전용| BRIDGE["dashboard bridge (:9108)<br/>exporter.py + notifier.py"]
    BROKER["Mosquitto (gateway)<br/>pwr/env/det status · det/alarm<br/>※ gt/# 구독 금지"] --> BRIDGE
    BRIDGE -->|/metrics| PROM["Prometheus"] --> GRAFANA
    BRIDGE -->|det/alarm start| ALERT["Telegram Bot / Email SMTP"]
```

## 2. 대시보드 패널 구성 (`blood-fridge-overview.json`)

아이디어톤 데모(`기존 모니터 vs 제안 시스템`) 콘셉트를 이어받아 상단에 비교 카드를 두고, 냉장고 변수(`$site`, `$fridge`)로 설비를 전환한다.

| 패널 | 데이터소스 | 조회 대상 (`docs/interfaces.md`) | 설명 |
| --- | --- | --- | --- |
| **기존 모니터 · 표시 온도 (`T_rep`)** | InfluxDB (`tele`) | `_measurement="est"`, `v_T_rep` | 냉장고 화면 표시 온도(조작 가능) |
| **제안 시스템 · 복원 온도 (`T_est`)** | InfluxDB (`tele`) | `_measurement="est"`, `v_T_est` | 전력 열모델·가상센서 복원 온도 |
| **위변조 경보 상태 / 운전 상태** | InfluxDB (`tele`) | `_measurement="est"`, `v_alarm`, `v_state` | 현재 경보 여부 및 `idle`/`cool`/`defrost` |
| **표시 온도(`T_rep`) vs 복원 온도(`T_est`) 겹쳐 보기** | InfluxDB (`tele`) | `v_T_rep`, `v_T_est`, `v_bin_ts` (`+3m` stop 확장) + `alarm` 주석 | 1~6°C 안전 범위 띠 + 규약 v1.5 늦은 발행에 대비해 `ts - 1m` 대신 `v_bin_ts` 기준 시각화 + 경보 주석 |
| **경보 구간 및 운전 상태 타임라인** | InfluxDB (`tele`) | `v_alarm`, `v_state` (`+1m range` + `timeShift -1m`) | 경보 활성 구간과 운전 상태 전환 시각화 |
| **독립 계측 전력 (`W`) 및 외기 온도 (`Ta`)** | InfluxDB (`tele`) | `_measurement="tele"`, `id=".../pwr"`, `v_W`, `v_Ta` | 대역 외 신뢰 채널의 소비 전력과 외기 온도 |
| **경보 이벤트 목록 (`det/alarm`)** | InfluxDB (`tele`) | `_measurement="alarm"`, `v_event`, `v_module`, `v_sensors`, `v_onset_ts`, `v_T_rep`, `v_T_est`, `late` (`timeShift -1m`) | 경보 시작·종료(구간 시각 기준), 원인 센서, 추정 시작 시각, 늦게 도착 여부 |
| **노드 `online` 상태** | Prometheus | `bft_node_online{node=~"pwr|env|det"}` | MQTT retain + LWT 기반 온라인 상태(`gt` 제외) |
| **게이트웨이 판정 (`verdict`) 개수 및 지연·거부 추이** | Prometheus | `bft_verdict_total` | 수용 계열 `ok`(초록)·`late`(파랑, 30초~1시간 늦은 `tele`·30초~24시간 늦은 `det/alarm`(v1.7) 수용·저장, InfluxDB 필드 `late=true`) 및 거부 계열 `replay`, `auth_fail`, `id_mismatch`, `stale`, `future`, `malformed`, `unknown_node` 누적·추이 |

## 3. 실행 방법

### 3.1 사전 조건: `gateway/` 기동 및 `tele` 읽기 전용 토큰 발급

`gateway/`가 먼저 실행되어 있어야 한다(`gateway/README.md` 참고). 그다음 **관리자 토큰 대신 `tele` 버킷 읽기 전용 토큰**을 발급한다.

```sh
# gateway/influx-secrets/admin/token의 관리자 토큰을 사용해 tele 전용 읽기 토큰 생성 (gt 버킷 권한 없음)
# (#85 이후 gateway/.env에는 INFLUX_TOKEN이 없다)
INFLUX_TOKEN=$(cat gateway/influx-secrets/admin/token) sh dashboard/tools/create_tele_ro_token.sh
```

### 3.2 환경변수 설정 및 대시보드 기동

```sh
cd dashboard
cp .env.example .env
# .env에 GF_ADMIN_PASSWORD, INFLUX_TELE_READ_TOKEN(위에서 발급한 읽기 전용 토큰),
# MQTT 접속 정보, (선택) TELEGRAM_* 또는 SMTP_* 값을 채운다.
docker compose up --build -d
```

- Grafana 접속: `http://127.0.0.1:3000` → 폴더 **Blood Fridge Testbed** → **혈액 냉장고 위변조 탐지·복원 실시간 대시보드**
- 브리지 메트릭 확인: `docker compose exec bridge python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:9108/metrics').read().decode())"`

### 3.3 에뮬레이터(#14) + 탐지기(#17)로 데이터 생성

하드웨어 없이 전체 파이프라인을 확인할 때는 각 폴더의 README에 따라 에뮬레이터와 탐지기를 실행한다.

- 에뮬레이터: `emulator/README.md` (PR #14)
- 실시간 탐지 엔진: `detection/README.md` (PR #17)

### 3.4 알림 단독 점검 (하드웨어·브로커 없이 실행)

```powershell
# 저장소 루트에서 실행 (서명 키 없이 시험할 때는 NOTIFY_ALLOW_UNSIGNED=1 명시 필요)
pip install -r dashboard/requirements.txt
$env:NOTIFY_ALLOW_UNSIGNED = "1"
python -m dashboard test-alert
```

`TELEGRAM_BOT_TOKEN`/`TELEGRAM_CHAT_ID` 또는 `SMTP_*`가 설정되어 있으면 실제 경보 메시지를 전송하고, 비어 있으면 표준 출력으로 경보 본문을 출력한다.

## 4. 테스트

```powershell
pip install -r dashboard/requirements.txt pytest ruff
ruff check --select E9,F63,F7,F82 dashboard
python -m pytest dashboard/tests -q
```

| 테스트 파일 | 검증 내용 |
| --- | --- |
| `tests/test_provisioning.py` | `datasources.yaml`의 `tele` 읽기 전용 토큰 사용, `dashboards.yaml`·`blood-fridge-overview.json` 필수 패널·1~6°C 임계값·`est`/`alarm` `+1m` 조회 경계 및 `timeShift(-1m)` 보정·늦게 도착한 `det/alarm` 구별 표시(`exists r.late`, 표 "늦게 도착" 열, 주석 `[늦게 도착]`), **모든 쿼리에서 `gt` 버킷·토픽 완전 배제**, `compose.yaml`의 `collector-state` 읽기 전용 마운트 및 `bridge-state` 영속 볼륨 |
| `tests/test_exporter.py` | `StatusStore`의 `pwr`/`env`/`det` 온라인·LWT 상태 갱신 및 `gt/status` 차단, SQLite `verdict` 읽기 전용 집계(`late` 포함), `/metrics`·`/healthz` HTTP 응답 |
| `tests/test_notifier.py` | `det/alarm` 규약 v1.3 순서 검증(`malformed`/`unknown_node` fail-closed/`id_mismatch`/`auth_fail`/`replay`/24시간 `stale`/`future`), MQTT 지속 세션 클라이언트(`clean_session=False`, MQTT 3.1.1, 고정 `client_id`), `power_lost`·`env_lost` 전용 제목 분리, **같은 냉장고·같은 `module` 반복 `start` 10분 묶기(`ALARM_COALESCE_S`, 지연 경보와 실시간 경보 묶음 창 분리·지연 요약 `[연결이 끊긴 동안 N회 발생]` 표시, 요약 항목 디스크 대기열 적재·재시작 유지·실패 재시도)**, `start` 뒤 `end`까지 밀린 경우 `start` 1회 지연 발송, `NOTIFY_ALLOW_UNSIGNED=1` 시험 플래그·경고 로그, `ALARM_STATE_PATH` 재시작 간 `(boot, seq)` 디스크 영속화, **write-ahead 채널별 디스크 재시도 대기열(대기열 선저장→`_last` 저장→성공 채널 삭제, 전송 도중 종료→재시작→재전송, 실패→지수 백오프 재시도 성공, 부분 채널 실패 격리, 첫 수신·재시도 공통 5분 초과~24시간 `[지연 전송]` 표시 및 중복 접두사 방지·24시간 초과 거부/폐기, 대기열 비밀정보 비저장·`subject` 검사·손상 JSON 복구·예외 시 `_in_flight` 해제)** 및 `on_message` 예외 보호 |

## 5. 스크린샷

PR #14(에뮬레이터), PR #17(실시간 탐지 엔진), PR #22(게이트웨이 `gt` 버킷 분리)가 `main`에 병합된 뒤 전체 파이프라인을 연동 실행한 실시간 화면 스크린샷을 이 절에 추가한다.

## 6. 알려진 한계 및 후속 요청

- **게이트웨이 MQTT 전용 구독 계정 (`dashboard`)**: `gateway/broker/policy.py`(#31, PR #45)에 대시보드 전용 읽기 계정 `dashboard`(비밀번호 환경변수 `MQTT_DASHBOARD`)가 정의되어 있습니다. 구독 필터는 `bft/v1/+/+/+/status`와 `bft/v1/+/+/det/alarm`을 허용하되 실제 수신은 개별 토픽(`bft/v1/{site}/{fridge}/{pwr,env,det}/status`, `bft/v1/{site}/{fridge}/det/alarm`)으로만 제한되어 `gt/status`와 `gt/tele`은 차단됩니다.
- **판정 코드 `late` (규약 v1.2, #27; `det/alarm`은 v1.7, #223)**: `tele`가 30초~1시간(3,600초), `det/alarm`이 30초~24시간(86,400초) 늦게 도착하면 거부되지 않고 `late`로 판정되어 InfluxDB에 필드 `late=true`와 함께 저장됩니다(제때 온 메시지에는 이 필드가 없습니다). Grafana 판정 패널에서는 거부(빨강)가 아닌 수용 계열의 파랑(`blue`)으로 구분하고, 경보 이벤트 목록 표("늦게 도착" 열)와 주석(`[늦게 도착]`)에서도 늦게 도착한 경보를 구별해 표시합니다. *(참고: `notifier.py`의 `det/alarm`은 5분 초과~24시간 이하를 `[지연 전송]`으로 발송하고 24시간 초과만 `stale`로 거부합니다.)*
- **MQTT 지속 세션(`clean_session=False`, MQTT 3.1.1)과 한계 (#209)**: 브리지 클라이언트는 고정 client ID `bft-dashboard-bridge`(`gateway/broker/policy.py`가 이 이름만 허용)와 `clean_session=False`로 접속해, 브리지가 잠시 꺼지거나 연결이 끊긴 동안 발행된 QoS 1 `det/alarm`을 재접속 시 이어 받습니다. 브로커(`gateway/broker/mosquitto.conf`, `broker-data` 볼륨)가 정상 재시작되면 세션과 대기 경보(QoS 1)가 남습니다. 다만 **① 강제 종료·정전 시에는 마지막 자동 저장 이후 최대 약 60초(`autosave_interval 60`)를 잃을 수 있으며, 클라이언트당 대기 한도(10만 건 또는 100 MB)에 닿으면 새 대기 메시지를 버립니다.** **② 한 번도 브로커에 접속한 적이 없는 브리지는 지속 세션이 없으므로 첫 접속 이전의 경보는 받지 못합니다.** 재접속 시마다 구독을 다시 보내므로 브로커가 재시작한 뒤에도 이후 경보는 정상 수신합니다.
- **알림 무결성 정책 (fail-closed + 24시간 stale 제한 + 재시작 영속 카운터)**: `det/alarm` 알림기는 `gateway/collector/integrity.py`의 `verify()` 규칙(`docs/interfaces.md` v1.1 순서)을 따릅니다. `BFT_KEY_*_DET` 키가 없으면 기본적으로 `unknown_node`로 거부하며, 서명 없는 시험 수신은 `NOTIFY_ALLOW_UNSIGNED=1`을 명시적으로 켠 경우에만 허용(시작 시 경고 로그 출력)합니다. 발행 후 `24시간(ALARM_QUEUE_MAX_AGE_S=86400)`이 지난 경보는 `stale`로 거부하고, `5분(ALARM_MAX_AGE_MS=300000)` 초과~24시간 이하는 버리지 않고 `[지연 전송]` 표시와 이미 끝난 경보일 수 있다는 안내를 붙여 보냅니다. 마지막으로 통과한 `(boot, seq)`를 `ALARM_STATE_PATH`(Docker `bridge-state` 볼륨)에 원자적으로 저장해 브리지 재시작 직후 브로커 QoS 1 재전달이나 재전송으로 중복 알림이 나가지 않도록 막습니다.
- **전송 실패 시 채널별 write-ahead 디스크 재시도 대기열 (지수 백오프)**: 검증 통과 시 **(a) 설정된 모든 채널의 대기열 항목을 먼저 디스크(`ALARM_QUEUE_PATH`, 기본값 `/var/lib/bft-bridge/alarm_retry_queue.json`, `bridge-state` 영속 볼륨 내)에 저장(`next_retry_ms = now`)** → **(b) 재전송 방지 카운터(`_last`) 저장** → **(c) 전송 성공 채널의 항목만 삭제** 순서로 동작합니다. 따라서 전송 도중 프로세스가 종료되더라도 재시작 뒤 대기열에서 즉시 재전송되며, 동일 MQTT 메시지는 `replay`로 차단됩니다. 실패 채널은 **지수 백오프**(`ALARM_RETRY_BASE_S=10`초 → 20초 → 40초 → …, 상한 `ALARM_RETRY_MAX_S=600`초)로 재시도됩니다. 텔레그램만 성공하고 메일만 실패한 경우 메일만 대기열에 남아 중복 알림이 나가지 않습니다. 대기열 JSON에는 봇 토큰·비밀번호·URL 등 비밀정보를 저장하지 않으며 최대 200건까지 보관합니다. **한도를 넘으면 전송 중(`_in_flight`) 항목과 냉장고·`module`·채널별 첫 경보는 보호하고, ① 요약 항목(`summary`) → ② 중간 반복 경보 순으로 오래된 것부터 생략**합니다(추가 시·파일 로드 시 동일 규칙). 생략 건수는 별도 파일(`<queue_stem>.dropped.json`, 예: `alarm_retry_queue.dropped.json`)에 영속 저장했다가 복구 시 **`"장애 중 N건 생략"`** 알림을 1회 보냅니다(실패 시 지수 백오프로 재시도 간격 증가; 백오프 상태는 메모리 보관). **생략 건수는 대기열 항목 기준(요약 한 건은 1건)**입니다.
- **`power_lost`·`env_lost` 경보 구분 및 반복 경보 묶기 (`ALARM_COALESCE_S=600`, 디스크 대기열 통합)**: 규약 v1.3의 `module == "power_lost"` 경보는 **`전력 채널 두절 경보`**, v1.5의 `module == "env_lost"` 경보는 **`온도 채널 두절 경보`**(본문에 **`두절 중에는 위변조를 탐지하지 못함`** 포함)로 위변조 경보와 구별해 알림·Grafana 표시(경보 테이블·주석)합니다(`T_rep`/`T_est` 생략 시 `N/A`). 두 경보는 서로 다른 `module`이므로 같은 분에 시작해도 각각 독립 알림이 나갑니다. 같은 냉장고·같은 `module`의 `start`가 기본 `10분`(`ALARM_COALESCE_S=600`, `0`이면 해제; 창 판정 `<`, 창 끝 정각은 새 창으로 시작해 요약 중복 발송 방지) 창 안에 다시 오면 즉시 재발송하지 않고 `_last` 저장 **전에** 요약 알림(`kind="summary"`, 제목 `[10분 안에 N회 발생] ...`, `created_ms`·`next_retry_ms` = 창 끝 시각)을 `#76` 디스크 대기열에 기록·갱신합니다. 따라서 재시작이나 전송 실패에도 요약 알림이 유실되지 않으며 창 끝 시각에 `[지연 전송]` 오표기 없이 발송됩니다(실패 시 지수 백오프 재시도). **밀린 지연 `start` 여러 건이 한꺼번에 들어오면 첫 건은 즉시 `[지연 전송]`으로 발송하고, 지연 경보의 묶음 창은 실시간 경보와 분리합니다. 지연 요약 제목은 `[지연 전송] [연결이 끊긴 동안 N회 발생]`으로 쓰고 이미 끝난 경보일 수 있다는 안내를 붙이며, 지연 경보가 새 실시간 경보를 묶거나 실시간 요약에 지연·종료 안내가 섞이지 않도록 합니다.** 프로세스를 재시작하면 **진행 중이던 묶음 창 시각은 새 창으로 시작**하되, 이미 대기열에 기록된 이전 창의 요약 항목은 예정된 창 끝 시각에 그대로 발송됩니다.
- **오래된 경보 처리 기준 (첫 수신·재시도 공통)**: 첫 수신 시점 또는 재시도 시점의 경과 시간(`now - 원본 ts`)이 **`5분(ALARM_MAX_AGE_MS)` 초과 ~ `24시간(ALARM_QUEUE_MAX_AGE_S=86400)` 이하**이면 `_format_delayed_message()`로 제목·본문에 **`[지연 전송]`** 표시(원본 대비 지연 분수 + 이미 끝난 경보일 수 있음 안내 한 줄 포함, 중복 접두사 방지)를 붙여 실시간 경보와 구분합니다. 브리지가 꺼진 동안 `start` 뒤에 `end`까지 난 경우에도 `start` 알림은 `[지연 전송]`으로 한 번 가고 `end`는 순번만 갱신합니다. **`24시간`을 초과**한 경우 첫 수신은 `stale`로 거부하고, 대기열 항목은 **폐기**하며 경고 로그(예외/식별자만, 비밀정보 제외)를 남깁니다. *(참고: 외부 전송은 성공했으나 직후 (c) 삭제 전에 프로세스가 종료되면 재시작 시 해당 채널이 1회 중복 전송될 수 있는 최소 1회(at-least-once) 구조이며, 경보 유실 방지 쪽을 우선합니다.)*
