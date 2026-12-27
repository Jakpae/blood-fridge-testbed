# 연구실 현장 점검표 (`lab-checklist.md`)

연구실에 처음 간 사람이 위에서 아래로 따라 하는 A4 두 장 분량의 점검표입니다.
세부 규약과 배선 절차는 [`safety.md`](safety.md), [`bringup.md`](bringup.md)를 보세요.

> **필수 안전 원칙**
> - 실제 병원·혈액원의 혈액 보관 장비에는 절대 연결하지 않습니다. 실험 전용 소형 냉장고만 씁니다.
> - AC 220V와 냉장고가 필요한 작업은 **소속 기관 전기 안전 담당자 확인·승인 전에는 시작하지 않습니다.**
> - AC 220V가 연결된 상태에서는 `pwr` ESP32 보드에 PC USB를 꽂지 않습니다.

---

## 1. 찾아볼 장비

연구실에 있는 장비를 체크하고, 있으면 모델명을 적습니다. (가격·사양은 실물 라벨로 확인)

| 확인 | 장비 | 필요한 조건 | 모델명 / 메모 |
| :---: | --- | --- | --- |
| [ ] | 게이트웨이 컴퓨터 | Raspberry Pi 4 이상(메모리 4GB 이상, 64비트 OS) 또는 Linux PC 1대 *(실물 ESP32용은 UDP 123 때문에 Linux 사용)* | |
| [ ] | ESP32 보드 | ESP32-WROOM-32 계열 2~3개 (`pwr` 1, `env` 1, 예비·측정용 1) | |
| [ ] | USB 케이블 | 데이터 통신 가능 케이블 (충전 전용 불가, 보드 단자 확인) | |
| [ ] | 공유기 | 캠퍼스 망과 분리된 격리망(`10.42.0.0/24`)용 | |
| [ ] | microSD 카드 | 게이트웨이용 (RPi 사용 시, 64GB 권장) / Linux PC면 내장 저장장치 확인 | |
| [ ] | USB LAN 어댑터 *(선택)* | 유선 포트 추가 또는 망 분리용 | |
| [ ] | ESP32 전력 측정 장비 | **USB 전류계 / INA219 / PPK2** 중 있는 것 *(실험 설계 D7 결정용)* | |
| [ ] | 온도 센서 | DS18B20(방수형/TO-92), SHT31 등 보유 중인 것 | |

*참고 (220V 작업 시 추가로 필요 — 있으면 메모):* [ ] PZEM-004T v3.0 + 100A 분리형 CT / [ ] BSS138 레벨 시프터 / [ ] 4.7 kΩ 저항 / [ ] AC 라인 분리기(230V/16A) / [ ] DC 5V/2A 어댑터 / [ ] 멀티미터(`CAT II 300V` 이상, 권장 `CAT III 600V` 이상)

---

## 2. 220V 없이 할 수 있는 일 (순서대로)

책상 위에서 저전압(USB)과 게이트웨이만으로 먼저 끝냅니다.

### 2-1. 게이트웨이 설치와 재부팅 확인 (`gateway/README.md`)
- [ ] Linux 게이트웨이에서 `sudo ss -lunp 'sport = :123'` 실행 → UDP 123이 비어 있는지 확인
- [ ] `docker version --format '{{.Server.Version}}'` 확인 (`28.0.0` 이상 권장; 미만이면 `compose.tls.yaml`로 `1883` 닫기)
- [ ] 호스트 UTC 시각 확인: `date -u`, `timedatectl status` (인터넷 없는 망에서는 전원을 켤 때마다 먼저 확인)
- [ ] `gateway/`에서 `python -m pip install -r requirements.txt` → `python tools/init_env.py` 실행 (`.env`의 `BIND_IP`, `NTP_NET` 확인)
- [ ] TLS 전용 구성으로 기동 (`COMPOSE_FILE=compose.yaml:compose.tls.yaml`, `MQTT_CA=certs/generated/ca.crt`, `MQTT_HOST=<게이트웨이IP>`) → `docker compose up -d --build`
- [ ] `certs/private/ca.key`를 별도 오프라인 저장소에 백업 *(브로커에는 마운트되지 않음)*
- [ ] `sudo systemctl enable docker` 실행
- [ ] **게이트웨이 재부팅** 후 `docker compose ps`로 `broker`, `influx`, `collector`, `chrony` 자동 복귀 확인
- [ ] 같은 격리망 PC에서 `chronyd -Q -t 10 'server <게이트웨이IP> iburst'`로 NTP 응답 확인

### 2-2. 에뮬레이터로 전체 연결 확인 (`emulator/README.md`)
- [ ] 같은 냉장고 ID(`fr01`)의 실물 노드가 꺼져 있는지 확인 *(client ID 충돌 방지)*
- [ ] 에뮬레이터 발행 확인: `python -m emulator --keys-file gateway/.env --auth-file gateway/.env --broker <게이트웨이IP> --tls --cafile gateway/certs/generated/ca.crt --speed 1 --duration-min 3`
  - 게이트웨이 기본값은 `CLOCK=wall`이므로 배속(`--speed > 1`)을 쓰면 표본 시각이 실제 시각을 5초 이상 앞질러 `future`로 거부됩니다.
- [ ] `gateway/`에서 `docker compose logs --tail=30 collector`로 `ok` 판정 확인
- [ ] 확인이 끝나면 실물 시험 전에 `fr01` 에뮬레이터 종료
- [ ] *(선택)* 자동 통합 검사 실행: `gateway/`에서 `LIVE=1 python -m pytest -q tests`

### 2-3. 실물 보드(`env-node`) TLS 접속과 폐기율 시험 (`#73`)
- [ ] `env-node`는 USB 전원만으로 동작하며, 센서가 없어도 결측(`null`)으로 발행합니다.
- [ ] `firmware/env-node/src/secrets.h` 설정 후 업로드(`pio run -t upload`) → 시리얼(`115200 bps`)에서 **`HMAC OK`** 확인
- [ ] `8883` 접속과 `status`(`sync:true`) 확인 *(접속 거부 시 [`bringup.md`](bringup.md) 3단계의 `subjectAltName` `DNS:<게이트웨이IP>` 점검 참조, `#235`)*
- [ ] 게이트웨이 `verdict`에서 `lab01/fr01/env`의 **`ok`** 판정 확인
- [ ] **30분 이상** 켜 두고 시리얼에 출력되는 `windows=… dropped=…` 기록 *(폐기율 `100 × dropped / windows`)*

### 2-4. ESP32 보드 한 개로 보안 전송 비용 측정 (`#230`)
- [ ] 준비 확인: ESP32 보드 1개, USB 데이터 케이블, 격리망 공유기, 확보한 전력 측정 장비(USB 전류계 / INA219 / PPK2)
- [ ] 안내 경로 확인 *(이슈 #230 병합 후 사용; 현재 저장소에는 아직 없음)*: `firmware/bench/`, `network/experiments/README.md`의 ESP32 절
- [ ] 측정 절차대로 평문 / HMAC / TLS / HMAC+TLS 조건 실행 후 시리얼 로그와 전력 측정값 저장

### 2-5. 게이트웨이 탐지 부하 측정 (`#231`)
- [ ] 안내 경로 확인 *(이슈 #231 병합 후 사용; 현재 저장소에는 아직 없음)*: `network/experiments/README.md`의 게이트웨이 부하 측정 절
- [ ] 게이트웨이 CPU·메모리·OS 정보와 함께 부하 측정 실행 및 결과 저장

---

## 3. 220V와 냉장고가 필요한 일

> **시작 조건**: 소속 기관 **전기 안전 담당자**의 배선·퓨즈·외함·무인 감지 점검과 승인이 끝나기 전에는 시작하지 않습니다.

- [ ] **안전 점검·승인**: [`safety.md`](safety.md) 1~6장 (라인 분리기, 양선 2A 퓨즈, 하이박스 밀폐, 누전차단기, 연기 감지기, `CAT` 등급 멀티미터)
- [ ] **무전원 배선·저전압 단독 시험**: [`bringup.md`](bringup.md) 1~2단계
- [ ] **펌웨어 규약·NTP·`late`·폐기율(`windows`/`dropped`) 확인**: [`bringup.md`](bringup.md) 3단계
- [ ] **AC 220V 통전 및 `verdict = ok` 확인** *(USB 분리 후)*: [`bringup.md`](bringup.md) 4단계
- [ ] **정상 운전 수집(최소 4일, 권장 7일 이상) → `export` → `calibrate`**: [`bringup.md`](bringup.md) 5단계

---

## 4. 끝나고 가져올 것

### 챙길 자료
- [ ] **장비 모델명 메모**: 위 1절 표를 채운 내용 (사진 또는 텍스트)
- [ ] **게이트웨이 환경 메모**: 보드/PC 모델, OS, CPU·메모리, Docker 버전 (`uname -a`, `docker version`)
- [ ] **시리얼 로그**: ESP32 `HMAC OK`, `windows=… dropped=…`, 오류·재접속 기록
- [ ] **결과 폴더**: 측정 CSV, `verdict` 집계 결과, `#230`·`#231` 출력 파일, 사건 일지(실물 수집 시)

### 절대 가져오거나 공유하지 않을 것
- [ ] 아래 비밀 파일이 결과 폴더·압축 파일·메신저·Git에 섞이지 않았는지 확인:
  - `gateway/.env`, `firmware/**/src/secrets.h`, `gateway/influx-secrets/` 전체
  - `*.key`, `*.pem` (특히 `certs/private/ca.key`, `server.key`)
  - Wi-Fi 비밀번호, MQTT 비밀번호, HMAC 키 *(공개 인증서 `ca.crt`만 노드에 배포)*
