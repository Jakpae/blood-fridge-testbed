# 실물 노드 점검 및 정상 운전 데이터 수집 절차서 (`bringup.md`)

- **작성 기준일**: 2026-12-20
- **기준 규약**: [`docs/interfaces.md`](../docs/interfaces.md) (v1.1)
- **연계 문서**: [`safety.md`](safety.md), [`pinmap.md`](pinmap.md), [`wiring.md`](wiring.md), [`datasheets.md`](datasheets.md), `firmware/README.md`, `gateway/README.md`, `detection/README.md`

> [!CAUTION]
> **안전 및 적용 범위 필수 원칙 (`AGENTS.md` 2-6)**
> 1. **실제 혈액 보관 장비 연결 금지**: 본 절차서의 모든 작업은 **실험 전용 소형 냉장고**에서만 수행합니다. 실제 병원·혈액원의 혈액 보관 냉장고에는 절대 연결하지 않습니다.
> 2. **AC 220V 작업은 사람이 직접 수행**: AC 220V 시판 라인 분리기(기본안, 또는 대안 연장선)·퓨즈·CT 체결 및 하이박스 밀폐는 반드시 [`safety.md`](safety.md)의 전 항목을 숙지한 **사람(연구자)이 전원 플러그를 완전히 뽑은 상태에서 직접 작업**합니다.
> 3. **AC 통전 중 PC USB 동시 연결 금지**: `PZEM-004T`에 AC 220V가 인가된 상태에서는 `pwr` ESP32 보드에 노트북/PC USB 케이블을 꽂지 않습니다([`safety.md`](safety.md) 2장). 펌웨어 업로드와 직렬 모니터(`115200 bps`) 점검은 반드시 **AC 220V 플러그를 분리한 저전압 상태**에서 수행합니다.

---

## 전체 진행 순서 요약

```mermaid
flowchart LR
    S1["1단계<br/>전원 인가 전<br/>배선·절연 점검"] --> S2["2단계<br/>저전압 노드별<br/>단독·단선 시험"]
    S2 --> S3["3단계<br/>#23 펌웨어 기능 확인<br/>(10초·HMAC·재전송·NTP)"]
    S3 --> S4["4단계<br/>게이트웨이 연동 및<br/>AC 통전 verdict=ok 확인"]
    S4 --> S5["5단계<br/>정상 운전 ≥4일 수집<br/>export → calibrate"]
```

---

## 1단계: 전원 인가 전 배선 및 절연 점검 (무전원 상태)

모든 어댑터(DC 5V)와 AC 220V 플러그, USB 케이블을 **분리한 상태**에서 멀티미터(저항/도통 모드)로 점검합니다. 핀 번호와 결선은 [`pinmap.md`](pinmap.md) 및 [`wiring.md`](wiring.md)를 기준으로 합니다.

### 점검 절차
1. **저전압 전원 레일 단락 검사 (`pwr`, `env` 공통)**
   - 각 ESP32 보드의 `VIN(5V)`–`GND` 간, `3V3`–`GND` 간 저항을 측정해 단락(`0 Ω` 또는 도통 비프음)이 없는지 확인합니다.
2. **환경 노드 (`env`: `lab01/fr01/env`) 핀 배선 확인 ([`pinmap.md`](pinmap.md) 3.1절)**
   - `T`(냉장실 내부 방수 DS18B20): `VDD → 3V3`, `GND → GND`, `DATA → GPIO 25` (+ `DATA`–`3V3` 사이 `4.7 kΩ` 풀업; 프로브 내장 풀업 제품은 중복 생략).
   - `Te`(증발기 배관 표면 방수 DS18B20): `VDD → 3V3`, `GND → GND`, `DATA → GPIO 26` (+ `4.7 kΩ` 풀업).
   - *(선택)* `Tc`(응축기 배관, `GPIO 27`): **현재 펌웨어(#23) 미지원 — 펌웨어 변경 필요(GPT)**. 현행 펌웨어는 `GPIO 25`(`T`)와 `GPIO 26`(`Te`)만 읽습니다. 기생 전원(VDD 미연결) 모드는 사용하지 않습니다.
3. **전력 노드 (`pwr`: `lab01/fr01/pwr`) 저전압 통신부 확인 ([`pinmap.md`](pinmap.md) 2절, [`wiring.md`](wiring.md) 2.2절)**
   - `BSS138` 4채널 레벨 시프터 기준 전압: `LV → ESP32 3V3`, `HV → +5V`, `GND` 공통 연결 확인.
   - UART 교차 및 감압 경로: `PZEM TX(5V) → BSS138 HV1 / LV1 → ESP32 GPIO 16(RX2)`, `ESP32 GPIO 17(TX2) → BSS138 LV2 / HV2 → PZEM RX(5V)`. **`PZEM TX`가 ESP32 GPIO에 직결되지 않았는지** 재확인합니다.
   - `PZEM-004T` 5V 급전 확인: 수동형 TTL 인터페이스([`datasheets.md`](datasheets.md) 2.1절, 매뉴얼 p. 7 `Section 5.1`)이므로 `5V, RX, TX, GND` 4핀이 모두 연결되어야 통신합니다.
   - 외기 온도 `Ta`: **DS18B20(기본 빌드: `DATA → GPIO 25`, `4.7 kΩ` → `3V3`) 또는 SHT31(`sht31` / `sht31-tls` 빌드: `GPIO 21 ↔ SDA`, `GPIO 22 ↔ SCL`, `3V3`, `GND`, 기본 주소 `0x45`, 실물 미검증) 중 하나만 선택해 연결**합니다([`firmware/power-node/README.md`](../firmware/power-node/README.md)). *(ADDR→GND 모듈은 `platformio.ini`에서 `-DBFT_SHT31_ADDR=0x44`로 변경 후 재빌드; SEN0331 V1.0은 SCL·SDA 각 `10 kΩ` 풀업 내장.)*
4. **AC 220V 계측부 무전원 안전 점검 (사람 직접 수행 — [`safety.md`](safety.md) 1~4장, 6장)**
   - **기본안 (시판 AC 라인 분리기, [`BOM.md`](BOM.md) 2장)**: 제품 정격이 **AC 220V/230V 이상, 16A(Schuko)**인지 확인합니다(북미 120V/15A NEMA 제품 사용 금지). 외함 균열·파손이 없고, `L–N`, `L–PE`, `N–PE` 간 단락이 없으며, 접지극(`PE`)이 입력 플러그에서 출력 소켓까지 연속(`0 Ω` 도통)되는지 확인합니다.
   - *(대안 — 연장선 외피 탈피 방식, **전기 안전 담당자 점검 필수**)*: 시판 라인 분리기가 없어 연장선 외피를 벗겨 분리한 경우, 내부 절연 피복(L/N/PE) 손상 여부·단락 없음·녹/황 `PE` 연속 도통을 확인하고 **전기 안전 담당자의 사전 승인**을 받은 뒤 사용합니다.
   - `PZEM-004T` 전압 입력 **두 선(`L`·`N`) 각각에 250V AC / 2A 퓨즈(총 2개)**가 직렬 장착되었는지 확인합니다 *(한국 무극성 콘센트 반전 삽입 대비; 퓨즈 종류(`50F` 유리관 35A vs `55T` 세라믹 1,500A)와 홀더 최종 선택은 전기 안전 담당자 확인 — [`BOM.md`](BOM.md) 2장, [`safety.md`](safety.md) 3장)*.
   - 100A 분리형 CT가 **라인 분리기의 `A×1` 루프(또는 대안 연장선의 `L`선 한 가닥)**에만 체결되고(L+N 동시 체결 금지; **데이터 수집 때는 `A×1`만 사용 — 펌웨어에 배율 설정이 없어 `A×10`을 쓰면 전력이 10배로 저장됨**), CT 2차 리드선이 `PZEM` CT 단자에 단단히 고정되었는지(개방 금지) 확인합니다.
   - 하이박스 뚜껑 밀폐 전에 AC 측과 DC 저압선이 분리 고정되었는지 확인합니다.

### 통과 기준
- `5V–GND`, `3V3–GND`, `AC L–N`, `AC L–PE`, `AC N–PE` 어느 구간에서도 단락이 없다.
- `PE` 접지선이 콘센트 플러그 접지극과 냉장고 콘센트 접지극 사이에 정상 도통된다.
- 각 1-Wire `DATA` 핀과 `3V3` 사이 저항이 약 `4.7 kΩ`(내장 풀업 병렬 시 `≥ 2 kΩ`)으로 측정된다.
- [`safety.md`](safety.md) 6장의 통전 전 체크리스트 6개 항목을 모두 충족한다.

### 실패하면 확인할 것
- **`3V3–GND` 저저항/단락**: DS18B20 방수 프로브 배선 색상 오결선(`VDD` 빨강 / `GND` 검정 뒤바뀜 — [`pinmap.md`](pinmap.md) 4장) 또는 브레드보드 전원 레일 오삽입 확인.
- **1-Wire `DATA–3V3` 저항 무한대(`OL`)**: `4.7 kΩ` 풀업 저항 누락 또는 냉납 확인.
- **`AC L–N` 저저항**: 냉장고 플러그를 아직 꽂지 않은 빈 라인 분리기(또는 빈 대안 연장선) 상태에서 측정했는지 확인(냉장고 연결 시 내부 회로 저항이 읽힘). **시판 라인 분리기가 빈 상태에서 저저항이면 즉시 폐기·교체**하고, 대안 연장선을 쓰는 경우 단자대·피복 탈피 부위 접촉을 전기 안전 담당자와 함께 재점검합니다.

---

## 2단계: 저전압 노드별 단독 시험 (센서 값 범위 및 단선·복구 시험)

**AC 220V 플러그는 뽑아 둔 채**, PC USB(또는 DC 5V 어댑터 단독)로 저전압만 인가하여 각 노드의 센서가 물리적으로 타당한 값을 읽는지, 센서 단선 시 멈추지 않고 `null` 결측으로 처리한 뒤 복구되는지 점검합니다.

### 점검 절차
1. **펌웨어 설정 및 빌드·업로드 (`firmware/README.md` 기준)**
   - 게이트웨이(`gateway/.env`)에서 생성된 노드별 계정 비밀번호와 32바이트 HMAC 키(64자리 hex)를 확인합니다(`gateway/README.md` 참조).
   - `firmware/env-node/src/secrets.example.h` → `src/secrets.h` 복사 후 실제 매크로 이름 5개(`BFT_SSID`, `BFT_WIFI_PASS`, `BFT_MQTT_PASS`, `BFT_KEY_HEX`, `BFT_CA_PEM`)를 채웁니다(`secrets.h`는 절대 커밋 금지):
     - `env-node`: `BFT_MQTT_PASS` ← `gateway/.env`의 `MQTT_FR01_ENV` 값, `BFT_KEY_HEX` ← `BFT_KEY_LAB01_FR01_ENV` 값
     - `power-node`: `BFT_MQTT_PASS` ← `gateway/.env`의 `MQTT_FR01_PWR` 값, `BFT_KEY_HEX` ← `BFT_KEY_LAB01_FR01_PWR` 값
     - `BFT_SSID` / `BFT_WIFI_PASS`: 실험망 Wi-Fi 이름·비밀번호 / `BFT_CA_PEM`: TLS 사용 시 `gateway/certs/generated/ca.crt` PEM 전체를 `\n` 줄바꿈 C 문자열로 입력(평문 `esp32` 환경은 빈 문자열 `""`).
   - `firmware/common/config.h`의 `BFT_SITE`(`"lab01"`), `BFT_FRIDGE`(`"fr01"`), `BFT_GATEWAY`(격리망 게이트웨이 IP, 기본 `"10.42.0.1"`)를 확인합니다.
   - 각 노드 폴더(`firmware/env-node`, `firmware/power-node`)에서 업로드하고 직렬 모니터를 엽니다(평문 격리망 시험은 `-e esp32`, TLS 운영/실험은 `-e tls`). **`power-node`에서 SHT31을 쓸 때는 `pio run -e sht31-tls -t upload`(평문 1883은 `-e sht31`)를 사용합니다**(실물 미검증, [`firmware/power-node/README.md`](../firmware/power-node/README.md)).
     ```sh
     # 기본(DS18B20) 업로드
     pio run -e tls -t upload
     # power-node에서 SHT31 사용 시 (평문 1883은 -e sht31)
     pio run -e sht31-tls -t upload
     pio device monitor -b 115200
     ```
   > [!WARNING]
   > **평문 빌드(`-e esp32`, `-e sht31`) 사용 시 게이트웨이 포트 주의**: 기본 설정(`gateway/compose.yaml`)에서는 평문 `1883` 포트가 게이트웨이 PC 내부(`127.0.0.1:1883`)에만 열려 있어 ESP32가 평문으로 접속할 수 없습니다. 격리된 실험망에서 평문 접속이 필요하면 [`gateway/README.md` — EXP-C에서만 격리망 평문 열기](../gateway/README.md#exp-c에서만-격리망-평문-열기) 절차대로 `compose.plain.yaml`을 적용해 열고(`docker compose -f compose.yaml -f compose.plain.yaml up -d --build`), `port broker 1883` 출력이 `10.42.0.1:1883` 같은 격리망 주소인지 확인하세요. 평문에서는 MQTT 비밀번호가 노출될 수 있으므로 실험 전용 계정만 씁니다.
   > **시험 뒤 반드시 기본 설정으로 되돌리기** (셸을 닫아도 이미 열린 포트는 남음): `gateway/`에서 `COMPOSE_FILE`, `MQTT_CA`, `MQTT_HOST`를 해제한 뒤 아래 명령으로 `127.0.0.1:1883` 복귀를 확인하세요(TLS 전용 운영 환경은 [`gateway/README.md` — 격리망에서 8883만 열기](../gateway/README.md#격리망에서-8883만-열기) 절차로 복귀).
   > ```sh
   > docker compose -f compose.yaml up -d
   > docker compose -f compose.yaml port broker 1883
   > ```
2. **`env` 노드 센서 범위 및 가온·냉각 반응 확인**
   - 상온 공기 중에서 `T`와 `Te`가 실내 온도 근처(예: `15~30 °C`)로 읽히는지 확인합니다 (`-127 °C` 또는 `85.00 °C` 초기값 고정 여부 점검).
   - 손가락이나 미온수로 `T` 프로브 끝을 감싸 온도가 부드럽게 상승하고, 얼음물(`0 °C` 근처)에서 하강하는지 확인합니다(`Te` 프로브도 동일 확인).
3. **`env` 노드 센서 단선·복구(Hot-unplug / Reconnect) 시험**
   - 동작 중 `Te`의 `DATA` 선(`GPIO 26`)만 **20초 이상** 분리해 지켜본 뒤 다시 연결합니다(끊긴 시간이 걸친 앞뒤 구간은 남은 표본의 평균이 나올 수 있고, 10초 구간 전체가 끊긴 구간만 `null`이 됩니다 — [`firmware/common/protocol.h`](../firmware/common/protocol.h) `Mean`).
   - 이어서 `T`의 `DATA` 선(`GPIO 25`)도 동일하게(20초 이상) 분리 후 재연결합니다.
4. **`pwr` 노드 저전압 단독 확인 (AC 미인가 상태)**
   - 외기 온도 `Ta`(**DS18B20(기본 빌드) 또는 SHT31(`sht31` / `sht31-tls` 빌드, 실물 미검증) 중 하나**)가 실내 온도로 정상 측정되는지 확인합니다. *(참고: `Tc` `GPIO 27`은 현재 펌웨어(#23) 미지원이므로 펌웨어 변경(GPT) 전에는 사용하지 않습니다.)*
   - **SHT31 단선·복구 시험 (실물 미검증)**: `SHT31`을 쓰는 경우 동작 중 `SDA` 선(`GPIO 21`)을 **20초 이상** 뺐다가 다시 꽂아, 끊긴 구간의 `Ta`가 `null`로 발행되고 전력 측정·MQTT 발행은 계속되며 재연결 후 다음 10초 구간부터 숫자로 복구되는지 확인합니다. *(끊긴 시간이 걸친 앞뒤 구간은 남은 표본의 평균이 나올 수 있고, 10초 구간 전체가 끊긴 구간만 `null`이 된다 — [`firmware/common/protocol.h`](../firmware/common/protocol.h) `Mean`.)*
   - AC 220V 미인가 상태에서는 `PZEM-004T`의 AC 측 전원이 꺼져 있으므로([`datasheets.md`](datasheets.md) 2.1절 `Picture 3.2`: 계측부는 `AC POWER SUPPLY` 급전), `PZEM` 응답 타임아웃 시 펌웨어가 블로킹·재부팅 없이 `W, V, I, PF, Wh`를 결측(`null`) 처리하고 `Ta`만 정상 포함해 동작하는지 확인합니다.

### 통과 기준
- 상온에서 `T`, `Te`, `Ta` 모두 `15~30 °C` 범위의 연속적인 실수값(소수점 2자리)을 출력하며, 두 센서 간 상온 편차가 `±1.0 °C` 이내다.
- 단일 센서를 분리했을 때 보드가 패닉/재부팅하지 않고 분리된 키만 `null`(또는 생략)로 내보내며, 나머지 센서는 정상 값을 유지한다. *(단, 끊긴 시간이 걸친 앞뒤 구간은 남은 표본의 평균이 나올 수 있고, 10초 구간 전체가 끊긴 구간만 `null`이 된다.)* 재연결 후 다음 10초 구간부터 정상 온도로 복귀한다.

### 실패하면 확인할 것
- **`-127 °C` 또는 항상 `null`**: `DATA` 핀 번호(`T=25`, `Te=26`, `Ta=25`) 오배선, `4.7 kΩ` 풀업 누락, 또는 `VDD(3.3V)` 단선 확인. *(`pwr` 노드에 `SHT31`을 달았다면 기본 빌드(`esp32`/`tls`)로 올리지 않았는지, 그리고 주소 설정(`0x45`/`0x44`)이 모듈 `ADDR` 배선과 맞는지 확인하세요.)*
- **`85.00 °C` 고정 출력**: DS18B20 전원 인가 직후 변환 완료(12비트 최대 750 ms) 전에 읽었거나 전원 접촉이 불안정한 경우. `VDD`가 `3V3`에 확실히 연결되었는지(기생 전원 아님) 확인.
- **센서 1개 분리 시 다른 센서까지 끊김**: 독립 핀(`GPIO 25`, `26`)이 아니라 같은 핀에 묶였거나 `3V3`–`GND`가 순간 단락되었는지 확인.

---

## 3단계: #23 펌웨어 핵심 규약 동작 확인 (10초 구간 · HMAC · 재전송 · NTP)

게이트웨이 컨테이너를 먼저 띄운 뒤, 노드가 [`docs/interfaces.md`](../docs/interfaces.md) 3~6장 및 `firmware/README.md`(#23) 규약대로 동작하는지 검증합니다.

### 점검 절차
1. **게이트웨이 및 로컬 NTP 기동 (`gateway/README.md` 기준)**
   - 게이트웨이 호스트 시계가 정확한지 먼저 확인한 뒤 `gateway/` 폴더에서 실행합니다:
     ```sh
     cd gateway
     python -m pip install -r requirements.txt
     python tools/init_env.py
     # 최초 기동 전 gateway/.env의 BIND_IP(예: 10.42.0.1)와 NTP_NET(예: 10.42.0.0/24) 확인
     docker compose config --quiet
     docker compose up --build -d
     ```
     *(기존 배포에서 `BIND_IP`를 변경했다면 `sh certs/make_certs.sh`를 직접 실행하지 말고—`.env`의 `BIND_IP`를 읽지 않음—[`gateway/certs/README.md` — 서버 인증서 갱신](../gateway/certs/README.md#서버-인증서-갱신) 절차를 따르세요.)*
     *(기본 설정에서는 `1883`이 `127.0.0.1:1883`에만 열리므로 ESP32 평문 빌드(`-e esp32`, `-e sht31`)로는 접속할 수 없습니다. 평문 시험이 필요할 때만 [`gateway/README.md` — EXP-C에서만 격리망 평문 열기](../gateway/README.md#exp-c에서만-격리망-평문-열기) 절차로 열고, 시험이 끝나면 위 2단계 경고 상자대로 `docker compose -f compose.yaml up -d`로 기본 설정에 되돌린 뒤 `port broker 1883`이 `127.0.0.1:1883`인지 확인하세요.)*
   - 같은 격리망 PC에서 NTP 응답을 확인합니다(주소는 실제 게이트웨이 IP로 교체):
     ```sh
     chronyd -Q -t 10 'server 10.42.0.1 iburst'
     ```
2. **부팅 자체 검사 · NVS `boot` 카운터 · SNTP 동기화 확인**
   - 노드를 부팅하면서 직렬 모니터(`115200 bps`)와 브로커 `status` 토픽을 확인합니다.
   - 부팅 시 `mbedTLS` 고정 벡터 자체 검사(`HMAC OK`)가 통과하고, SNTP 동기화가 완료되기 전에는 `tele`를 발행하지 않으며(평문 모드는 `status.sync=false` 발행 후 동기화 시 `sync=true`, TLS 모드는 동기화 완료 후 8883 접속) 이후 `status`에 `{"online":true,...,"sync":true,"speed":1}`이 retain되는지 확인합니다.
   - 보드 `EN(RST)` 버튼을 한 번 눌러 재부팅했을 때 `body.boot` 값이 직전보다 **정확히 `1` 증가**하고 `seq`가 `0`부터 다시 시작하는지 확인합니다.
3. **10초 UTC 구간 정렬 및 HMAC 서명 확인**
   - 발행되는 `tele` 메시지의 `ts`(epoch ms)가 `10000`으로 나누어떨어지는 **UTC 10초 경계(`…:00, :10, :20, :30, :40, :50`)**인지, 1분 동안 정확히 **6건**이 도착하는지 확인합니다.
   - 봉투 형식이 `{"body":"{\"id\":\"lab01/fr01/env\",...}","tag":"<64자 소문자 hex>"}`인지 확인합니다.
4. **네트워크 단절 보관(RAM 대기열) 후 재전송 시험**
   - **짧은 단절 시험 (≤ 20초)**: 게이트웨이 브로커를 약 15초간 중지(`docker compose stop broker` → 15초 후 `docker compose start broker`)하거나 Wi-Fi AP를 잠깐 끊었다가 복구합니다. 단절 중 측정된 1~2개 10초 표본이 복구 직후 원래 `ts`와 연속된 `seq` 순서대로 재전송되어 `verdict`에 **`ok`**로 기록되는지 확인합니다.
   - **긴 단절 시험 (> 30초, 예: 60초)**: 60초간 단절 후 복구합니다. #23 펌웨어는 RAM에 최대 360건(1시간)을 보관해 순서대로 재전송하며, 현행 게이트웨이 기본 `CLOCK=wall`에서는 30초가 지난 과거 `ts` 표본이 규약 6장에 따라 **`stale`**로 판정·기록되고 최신(30초 이내) 표본부터 다시 **`ok`**로 전환되는지 확인합니다. *(참고: 이슈 #27 `late` 저장 규약이 추후 승인·적용되면 1시간 이내 지연 표본은 `late`로 판정됩니다.)*

### 통과 기준
- 부팅 시 `mbedTLS` 자체 검사를 통과하고, 재부팅 시 `boot`가 `+1` 단조 증가한다.
- SNTP 미동기화 상태에서는 `tele`가 0건 발행되고, 동기화 후 모든 `tele`의 `ts % 10000 == 0`을 만족한다.
- 20초 이내 단절 복구 시 **`ok`로 판정된 `seq`에 누락이 없다. 응답(PUBACK)을 못 받고 재전송한 표본은 `replay`로 기록될 수 있다.** 30초 초과 단절 복구 시 과거 보관 표본은 `stale`로 기록된 뒤 실시간 표본이 즉시 `ok`로 정상화된다.

### 실패하면 확인할 것
- **SNTP 동기화 무한 대기 (`tele` 미발행)**: 게이트웨이 `chrony` 컨테이너 실행 상태(`docker compose ps`), 호스트 UDP `123` 방화벽 허용 여부, `gateway/.env`의 `NTP_NET` 대역에 노드 IP가 포함되는지 확인.
- **TLS(8883) 연결 실패**: `BFT_CA_PEM`이 현재 `gateway/certs/generated/ca.crt`와 일치하는지, `BFT_GATEWAY` IP가 서버 인증서 SAN(`BIND_IP`)과 일치하는지 확인.
- **재부팅 후 `replay` 연속 발생**: NVS 파티션 초기화나 보드 교체로 `boot`가 게이트웨이 `counters` 테이블에 기록된 값보다 작아진 경우. 새 보드 교체 시 게이트웨이 `counters`의 해당 `id` 행을 확인·정리하거나 `boot` 카운터를 맞춰야 함(`firmware/README.md` 참조).

---

## 4단계: AC 220V 실부하 연결 및 게이트웨이 `verdict = ok` · `tele` 적재 확인

> [!WARNING]
> **AC 220V 통전 전 필수 조치 (사람 직접 수행)**
> 1. `pwr` 노드에 연결된 **PC USB 케이블을 반드시 제거**하고 외부 DC 5V/2A 어댑터(`P9582` + `REX-001`)로만 전원을 공급합니다.
> 2. 하이박스 외함 뚜껑을 완전히 닫아 나사로 고정하고 `위험: AC 220V 내부 노출` 경고 라벨을 부착한 뒤([`safety.md`](safety.md) 4장), 누전차단기(ELCB) 보호 콘센트에 연결합니다.

### 점검 절차
1. **센서 실물 배치 ([`wiring.md`](wiring.md) 4장 기준)**
   - `T`: 실험용 냉장고 냉장실 중앙 공기 중에 고정(냉각판 직접 접촉 피함, 도어 가스켓 틈 최소화).
   - `Te`: 증발기 흡입/입구 동관 표면에 **써멀패드**를 끼워 밀착시키고 케이블타이로 고정한 뒤 외부를 **단열 테이프**로 감싸 외기 간섭을 차단합니다(배관 손상·변형 절대 금지 — `R600a` 누설 방지).
   - `Ta`: 냉장고 측면 **30 cm 이상 이격**된 통기 공간에 고정(후면 응축기 열기·하이박스 내부 발열 회피).
2. **통전 및 전력·온도 측정값 확인**
   - 시판 라인 분리기(또는 전기 안전 담당자 점검을 마친 대안 연장선)에 실험용 냉장고를 꽂고 통전합니다.
   - `gateway/`에서 수집기 로그와 SQLite `verdict` 판정 집계(토픽별·판정 코드별)를 확인합니다. `verdict` 테이블 열은 `received, topic, code, id, boot, seq, ts, payload_sha256`입니다(`gateway/collector/main.py`, 기존 로그 행은 추가 열이 `NULL`):
     ```sh
     cd gateway
     docker compose logs --tail=30 collector
     docker compose exec collector python -c "import sqlite3; print(sqlite3.connect('state/gateway.db').execute('select topic,code,count(*) from verdict group by topic,code').fetchall())"
     ```
3. **물리 파형 타당성 확인 (냉각 `cool` ↔ 대기 `idle` 1주기 이상 관찰)**
   - 컴프레서 가동(`cool`) 중 `pwr/tele`의 전압 `V`가 약 `210~235 V`, 유효전력 `W`가 양수 정격 범위(소형 냉장고 통상 `40~150 W`, 중형 `80~300 W`), 역률 `PF`가 `0.50~0.99`, `Wh`가 단조 증가하는지 확인합니다.
   - 컴프레서 가동 후 증발기 배관 온도 `Te`가 내부 공기 온도 `T`보다 먼저 영하(또는 저온)로 급강하하고, 컴프레서 정지(`idle`) 시 `W`가 대기전력(수 W 이하)으로 떨어지며 `Te`가 상승하는지 확인합니다.

### 통과 기준
- 30분 이상 연속 운전 동안 `lab01/fr01/pwr` 및 `lab01/fr01/env`의 신규 판정이 **100% `ok`**이며, `auth_fail`, `id_mismatch`, `unknown_node`, `malformed`, `replay`, `future`가 **0건**이다.
- `V`, `I`, `W`, `PF`, `Wh`, `Ta`, `T`, `Te`가 모두 InfluxDB `tele` 버킷에 10초 간격(분당 6점)으로 적재되며, 컴프레서 가동/정지 전환이 `W`와 `Te`에서 동시에 관측된다.

### 실패하면 확인할 것
- **`V`는 `220 V` 부근이나 컴프레서가 돌아도 `I = 0`, `W = 0`**: CT 클램프가 `L`선 단독이 아니라 **`L+N` 두 가닥을 함께 감쌌거나**(전류 상쇄), CT 코어 잠금장치가 덜 닫혔는지(전원 차단 후!) 확인.
- **`auth_fail` 발생**: 해당 노드의 `secrets.h` HMAC 키와 `gateway/.env`의 `BFT_KEY_LAB01_FR01_{PWR,ENV}` 값이 일치하는지 확인.
- **`unknown_node` 또는 `id_mismatch` 발생**: `gateway/.env`의 `SITE`, `FRIDGES` 설정과 펌웨어 `common/config.h`(`BFT_SITE`, `BFT_FRIDGE`)가 일치하는지 확인.
- **`Te`가 `T`와 거의 차이가 없음**: `Te` 프로브가 증발기 냉매 동관이 아닌 플라스틱 내벽/단열재 위에 붙었거나 단열 테이프가 들떠 외기가 유입되는지 확인.

---

## 5단계: 정상 운전 데이터 수집 (4일 이상) · 내보내기(`export`) · 보정(`calibrate`)

실시간 탐지 엔진(`detection/`)의 전력 상태 GMM, 가상 온도 센서(`VirtualTemp`), 열모델(`ThermalModel`) 및 CUSUM 임계값을 실물 냉장고 특성에 맞게 학습시키기 위해 **최소 4일(96시간 = 5,760분) 이상, 권장 5~7일** 동안 조작 없는 정상 운전 데이터를 수집합니다.

### 5.1 수집 조건 및 주의사항
- **목표 온도 설정**: 혈액 보관 기준 범위(`1~6 °C`) 내 중심값(예: **`4 °C`**)으로 냉장고 온도 조절기를 고정하고, 내부 열용량 모사를 위해 물통(예: 500 mL~1 L 생수병 2~4개)을 넣은 뒤 온도가 안정화된 시점부터 4일 이상 연속 수집합니다.
- **무인 가동 안전 점검**: 초기 24시간 동안 외함·콘센트 발열 이상이 없는지 비접촉 적외선 온도계로 점검하고 주변 가연물을 치웁니다([`safety.md`](safety.md) 5장).
- **원본 데이터 git 외부 보관**: 내보낸 실측 CSV와 일지 원본은 `data/` 아래(또는 외부 백업 스토리지)에 두며 **절대 git 저장소에 커밋하지 않습니다**(`AGENTS.md` 3장, `docs/interfaces.md` 7장).

### 5.2 수집 중 사건 일지(Event Log) 기록 양식

수집 기간 중 문 열림, 자동 제상(간냉식 모델), 정전, 네트워크 재기동, 실내 공조기 급변 등이 발생하면 보정 데이터 정제 및 이상 구간 해석을 위해 아래 양식(`data/fr01_event_log.md` 또는 `.csv`, git 외부 보관)에 반드시 시각(UTC 및 KST 병기 권장)과 내용을 기록합니다.

| 기록 번호 | 발생 시작 시각 (KST, `+09:00`) | 종료/복구 시각 (KST) | 사건 구분 (`door` / `defrost` / `power_outage` / `net_drop` / `hvac` / `other`) | 상세 내용 (예: 문 열림 시간·사유, 정전 범위) | 보정 데이터 처리 메모 (포함 / 제외 여부) | 기록자 |
|---:|---|---|---|---|---|---|
| 1 | `2026-12-21 10:15:00` | `2026-12-21 10:15:20` | `door` | 내부 기준 온도계 육안 확인을 위해 20초간 개방 | 일상 개방 수준 — 포함 | 홍길동 |
| 2 | `2026-12-22 03:40:00` | `2026-12-22 04:05:00` | `defrost` | 간냉식 주기적 자동 제상 히터 가동 관측 (`W` 상승) | 정상 제상 학습용 — **필수 포함** | 홍길동 |
| 3 | `2026-12-23 14:00:00` | `2026-12-23 14:12:00` | `power_outage` | 연구실 분전반 점검으로 12분간 정전 후 복구 | 비정상 정전 구간 — 필요 시 슬라이싱 검토 | 홍길동 |

### 5.3 저장소 CLI로 1분 CSV 내보내기 (`detection export`) 및 아티팩트 보정 (`detection calibrate`)

데이터 형식을 새로 만들지 않고 **저장소 루트에서 `detection` 공식 CLI(`detection/README.md` #25 기준)**를 그대로 실행합니다.

1. **InfluxDB `tele` 버킷 → 1분 간격 보정용 CSV 내보내기**
   ```powershell
   pip install -r detection/requirements.txt

   # gateway/influx-secrets/read/.env에서 읽기 전용 INFLUX_READ_TOKEN을 읽어 최근 7일(-7d) 또는 지정 구간 내보내기
   # (#85 이후 gateway/.env에는 INFLUX_TOKEN이 없으며, INFLUX_URL 기본값 http://127.0.0.1:8086 사용. 다른 PC면 --influx-url 지정)
   python -m detection export --env-file gateway/influx-secrets/read/.env --fridge fr01 --start -7d --out data/fr01_normal.csv

   # (INFLUX_URL, INFLUX_READ_TOKEN이 이미 셸 환경변수에 설정되어 있다면 --env-file 생략 가능)
   python -m detection export --fridge fr01 --start -7d --out data/fr01_normal.csv

   # 특정 안정화 시작·종료 시각(UTC)을 정확히 자를 때:
   python -m detection export --env-file gateway/influx-secrets/read/.env --site lab01 --fridge fr01 --start 2026-12-21T00:00:00Z --stop 2026-12-26T00:00:00Z --out data/fr01_normal.csv
   ```
   - 생성되는 `data/fr01_normal.csv`는 **1분 간격**이며 열 구성은 `T, W, Ta, P`(압력 센서가 없으면 `Te`가 실시간 탐지기와 동일한 포화압력 변환 규칙 `env_pressure_bar`를 거쳐 `P`[bar] 열로 자동 변환됨; 외부 1분 CSV 직접 입력 시에도 `T, W, Ta, P 또는 Te` 지원)입니다.
2. **실측 정상 운전 CSV로 탐지기 보정 아티팩트 생성 (`calibrate --csv`)**
   ```powershell
   python -m detection calibrate --csv data/fr01_normal.csv --out detection/artifacts/fr01.joblib
   ```
   - 참고: 실측 데이터에는 에뮬레이터와 달리 정답 운전 상태 라벨이 없으므로 출력 로그에서 `'전력 상태 정확도'`가 `측정 불가`로 표시되는 것은 정상 동작입니다(`detection/README.md` 참조).
3. **보정된 아티팩트로 실시간 스트리밍 탐지 기동 확인 (`detection run`)**
   ```powershell
   python -m detection run --artifact detection/artifacts/fr01.joblib --keys-file gateway/.env --auth-file gateway/.env --broker 10.42.0.1 --tls --cafile gateway/certs/generated/ca.crt
   ```

### 통과 기준
- `detection export` 실행 시 표준 오류(stderr)의 `저장: data/fr01_normal.csv (<N>분 = <D>일, 열 [...])` 줄에서 **`N ≥ 5760`(`D ≥ 4.0`)**이고, `"주의: calibrate --csv에는 정상 운전 4일 이상이 필요하다"` 경고가 나타나지 않는다. (4일 미만이면 `calibrate`가 `정상 운전 데이터가 최소 4일(5760분) 필요하다`로 종료한다.)
- 내보낸 CSV의 결측 비율이 전체 분의 `1%` 미만이고, `T`가 목표 보관 범위(`1~6 °C`) 내에서 주기적 냉각 사이클을 보인다.
- `detection calibrate --csv`가 오류 없이 `detection/artifacts/fr01.joblib`을 생성하며, 이어서 `detection run` 기동 시 **`det/est`는 처음부터 매분 발행되고, 처음 30분은 경보만 억제**되며 이후 정상 운전 상태에서 오경보(`det/alarm` `start`)가 발생하지 않는다.

### 실패하면 확인할 것
- **`export` 행 수가 `5760분(4.0일)` 미만 또는 0행**: `--start`/`--stop` 시간 범위(UTC 기준), `--site`/`--fridge` 이름(`lab01`/`fr01`), InfluxDB 주소(`--influx-url` 또는 `INFLUX_URL` 환경변수, 없으면 `http://127.0.0.1:8086`)와 `gateway/influx-secrets/read/.env`의 `INFLUX_READ_TOKEN` 확인(#85 이후 `gateway/.env`에는 `INFLUX_TOKEN`이 없음).
- **`Ta` 열이 전부 비어 `calibrate`가 실패**: `pwr` 노드에 `SHT31`을 달았는데 기본 빌드(`esp32`/`tls`)로 올리지 않았는지, `sht31`/`sht31-tls` 빌드의 주소 설정(`0x45`/`0x44`)이 모듈 `ADDR` 배선과 맞는지 확인하세요([`firmware/power-node/README.md`](../firmware/power-node/README.md)). 기본 빌드(DS18B20)를 쓴다면 `GPIO 25` 배선·풀업을 점검합니다.
- **`calibrate` 중 열모델/GMM 수렴 불량 또는 비정상 계수**:
  1. 수집 기간 중 냉장고 컴프레서가 인버터 연속 변조 방식으로 동작했는지 확인(현행 엔진은 정속형 `u ∈ {0,1}` 전제 — [`BOM.md`](BOM.md) 3장).
  2. `Ta` 센서가 응축기 배기열이나 하이박스 발열에 노출되어 외기 온도가 왜곡되지 않았는지 확인.
  3. 사건 일지(5.2절)와 대조해 장시간 정전·문 열림 방치 구간이 포함되었다면 `--start`/`--stop`으로 정상 연속 4일 이상 구간을 지정해 다시 내보낸다.
