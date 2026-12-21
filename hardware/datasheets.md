# 주요 부품 데이터시트 및 사양 요약 (`datasheets.md`)

- **조사 및 원문 검증 날짜**: 2026-12-20
- **기준 규약**: [`docs/interfaces.md`](../docs/interfaces.md) v1 (1 Hz 샘플링 → 10초 평균 `tele` 발행 → 1분 구간 재집계)
- **표기 원칙**: 제조사 데이터시트 원문에서 확인된 사양과 위치(쪽·절·표·그림 번호)를 함께 적고, 원문에 기재되지 않은 세부 수치는 추측하지 않고 `(미확인)`과 사유를 표시합니다.

---

## 1. 데이터시트 및 공식 문서 링크

| 부품 | 제조사 | 데이터시트 / 공식 매뉴얼 URL | 확인 날짜 | 비고 |
|---|---|---|---|---|
| **ESP32-WROOM-32D** | Espressif | [ESP32-WROOM-32D & 32U Datasheet (PDF)](https://www.espressif.com/sites/default/files/documentation/esp32-wroom-32d_esp32-wroom-32u_datasheet_en.pdf) | 2026-12-20 | HTTP 200 확인, DevKitC V4 탑재 모듈 |
| **PZEM-004T v3.0** | Ningbo Peacefair | [User Manual (PDF 아카이브)](https://raw.githubusercontent.com/pkarun/Blynk-PZEM-004T-v3.0-Multiple-device/master/PZEM-004T-v3.0-User-Manual-Official.pdf) / [원본 문서 모음](https://github.com/im-0/pzem-004t-original-docs) | 2026-12-20 | 제조사 공식 웹 영문 PDF 직링크 미제공 `(미확인 — 제조사 사이트 상시 공개 URL 없음)` → 배포판 PDF 전 7쪽 직접 열람 확인 |
| **DS18B20** | Analog Devices (구 Maxim) | [DS18B20 Datasheet (PDF)](https://www.analog.com/media/en/technical-documentation/data-sheets/DS18B20.pdf) | 2026-12-20 | 방수 프로브(`DFR0198`, EM Tech)·TO-92 공통 코어 IC |
| **SHT31 (SHT3x-DIS)** | Sensirion | [HT_DS_SHT3x_DIS.pdf (DigiKey 미러)](https://media.digikey.com/pdf/Data%20Sheets/Sensirion%20PDFs/HT_DS_SHT3x_DIS.pdf) / [Sensirion 다운로드 센터](https://www.sensirion.com/en/downloads/download-center) | 2026-12-20 | 권장 외기 온도 `Ta` 센서 (`SEN0331`) |
| **Raspberry Pi 5 & Active Cooler** | Raspberry Pi Ltd. | [Raspberry Pi 5 Product Brief (PDF)](https://datasheets.raspberrypi.com/rpi5/raspberry-pi-5-product-brief.pdf) / [Active Cooler Brief (PDF)](https://datasheets.raspberrypi.com/cooling/raspberry-pi-active-cooler-product-brief.pdf) | 2026-12-20 | HTTP 200 확인, 게이트웨이 SBC 및 공식 쿨러 |
| **유리관 퓨즈 `50F` (`5×20mm` 2A)** | ORISEL | [ORISEL 50F/52F Datasheet (PDF)](https://www.devicemart.co.kr/goods/download?id=13165782&rank=1) / [제조사 제품 페이지](https://orisel.com/kr/bbs/board.php?bo_table=Cartridge_Axial&wr_id=20) | 2026-12-20 | HTTP 200 전 1쪽 직접 열람 확인 (`DataSheet<Aug.2020>`), 차단용량 35A |
| **세라믹 퓨즈 `55T` (`5×20mm` 2A, 고차단용량 후보)** | ORISEL | [ORISEL 55T/56T Datasheet (PDF)](https://www.devicemart.co.kr/goods/download?id=13093052&rank=1) / [디바이스마트 판매 페이지](https://www.devicemart.co.kr/goods/view?no=13093052) | 2026-12-22 | HTTP 200 전 1쪽 시각 열람 확인 (`DataSheet<Aug.2020>`), **차단용량 1,500A**, 지연형(Time Lag) |
| **퓨즈홀더 `R3-11` (`5×20mm`)** | 디바이스마트 유통 (`R3-11`) | [상품 규격 페이지 (`10A 250VAC`)](https://www.devicemart.co.kr/goods/view?no=35331) / [첨부 SGS 재질 성적서 (PDF)](https://www.devicemart.co.kr/goods/download?id=35331&rank=1) | 2026-12-20 | HTTP 200 확인 (`10A 250VAC`, 페놀 성형재 `PMC` 성적서 p. 16) |
| **소형 PCB 릴레이 `SRD-05VDC-SL-C` *(참고·직결 금지 근거)*** | Songle Relay | [Songle SRD Series Datasheet (유통사 Handsontec 사본 PDF)](https://www.handsontec.com/dataspecs/relay/SRD-05VDC-SL-C.pdf) | 2026-12-20 | 유통사(Handsontec) 배포 사본, HTTP 200 전 4쪽 직접 열람 확인 — **본 BOM 미사용**(AC 컴프레서 유도부하 직결 위험 근거용) |

---

## 2. 부품별 핵심 사양 요약

### 2.1 PZEM-004T v3.0 (100A 외부 CT 모델 — 매뉴얼 전 7쪽 대조)

| 항목 | 사양 | 매뉴얼 원문 위치 |
|---|---|---|
| 모델 구분 | `PZEM-004T-100A`: 외부 변류기(external transformer) 방식 0~100 A (`10A` 내장 션트 모델과 구분) | p. 1, `Overview` |
| 통신 방식 | 수동형(외부 5V 급전 필수) UART TTL (`5V, RX, TX, GND`), 옵토커플러 절연 / **Modbus-RTU** (9,600 bps, 8N1) | p. 1 `Overview`, p. 2 `Section 2.1`, p. 6 `Picture 3.2`, p. 7 `Section 5.1` *(※ p. 2 `Section 1.8/2.1`의 "RS485" 문구는 제조사 오기이며 실제 단자는 p. 6~7의 5V TTL 4핀)* |
| 지원 기능 코드 | `0x03`(Holding 읽기), `0x04`(Input 읽기), `0x06`(단일 쓰기), `0x41`(교정, 내부 전용 `0xF8`), `0x42`(전력량 리셋) | p. 3 `Section 2.2~2.3`, p. 4 `Section 2.4`, p. 5 `Section 2.5~2.6` |
| 전압 측정 | 80~260 V AC / 분해능 0.1 V (`0x0000`) / 정확도 **0.5%** | p. 1 `Section 1.1 (1.1.1~1.1.3)`, p. 3 `Section 2.3` 레지스터 표 |
| 전류 측정 (CT 정격) | **0~100 A** (`PZEM-004T-100A`) / 시동 전류 **0.02 A** / 분해능 0.001 A (`0x0001~0x0002`) / 정확도 **0.5%** | p. 1 `Section 1.2 (1.2.1~1.2.4)`, p. 3 `Section 2.3` 레지스터 표, p. 7 `Picture 4.2` |
| 유효전력 측정 | 0~23 kW / 시동 전력 **0.4 W** / 분해능 0.1 W (`0x0003~0x0004`) / 정확도 **0.5%** | p. 1 `Section 1.3 (1.3.1~1.3.5)`, p. 3 `Section 2.3` 레지스터 표 |
| 역률 / 주파수 / 누적 전력량 | PF: 0.00~1.00 (0.01, **1%**) / 주파수: 45~65 Hz (0.1 Hz, **0.5%**) / 전력량: 0~9999.99 kWh (1 Wh, **0.5%**) | p. 2 `Section 1.4~1.6`, p. 3 `Section 2.3` 레지스터 표 (`0x0005~0x0008`) |
| 동작 온도 | -20 °C ~ +60 °C | p. 7 `Section 5.2` |

### 2.2 DS18B20

| 항목 | 사양 |
|---|---|
| 통신 방식 | **1-Wire** (데이터선 1가닥 + GND, 4.7kΩ 외부 풀업 저항 권장) |
| 전원 전압 | **3.0 V ~ 5.5 V** (본 설계는 3.3V 일반 전원 모드 사용, 기생 전원 미사용) |
| 측정 범위 / 정확도 | -55 °C ~ +125 °C / **±0.5 °C** (-10 °C ~ +85 °C 구간) |
| 분해능 / 변환 시간 | 9~12비트 (기본 **12비트 = 0.0625 °C**, 최대 변환 시간 **750 ms**) |

### 2.3 SHT31 (`SEN0331` / `SHT3x-DIS`, 권장 외기 `Ta` 센서)

| 항목 | 사양 |
|---|---|
| 통신 방식 / 전원 | **I2C** (최대 1 MHz, 주소 `0x44` 또는 `0x45`) / 2.15 V ~ 5.5 V |
| 정확도 | 온도 **±0.2 °C** (typ., 0 °C ~ 90 °C) / 습도 **±2 %RH** (typ.) |
| 비고 | 본 설계 `pwr/tele` v1에는 `Ta`(온도)만 포함. 습도 활용 시 별도 규약 제안(`interface-change`) 필요 |

### 2.4 ESP32-WROOM-32D

| 항목 | 사양 |
|---|---|
| 무선 / 로직 전압 | Wi-Fi 802.11 b/g/n (2.4 GHz), BLE / **3.3 V** (GPIO는 **5V 비허용**) |
| 하드웨어 제약 | Strapping(`0, 2, 5, 12, 15`), Flash(`6~11`), Input-only(`34, 35, 36, 39`), **ADC2(`0, 2, 4, 12~15, 25~27`)는 Wi-Fi 활성 시 아날로그 읽기 불가** |
| 암호화 / 시간 | `mbedTLS` HMAC-SHA256, NVS(`boot` 카운터 저장), SNTP 지원 (이슈 #4 요구사항 충족) |

### 2.5 Raspberry Pi 5 (4GB)

| 항목 | 사양 |
|---|---|
| SoC / RAM | Broadcom BCM2712 (4코어 Arm Cortex-A76, 2.4 GHz) / LPDDR4X-4267 4GB |
| 전원 요구 | **USB-C 5.1V / 5A DC (27W USB PD)**. 5V/3A 어댑터 사용 시 USB 포트 총 전류가 600 mA로 제한 (공식 27W PSU 사용 시 1.6 A 해제 — `Raspberry Pi 5 Product Brief` p. 2 Specifications 표) |

### 2.6 안전 관련 사양 및 데이터시트 원문 위치 요약 (CT · 절연 · 퓨즈 · 릴레이)

[`safety.md`](safety.md)의 모든 AC 220V 보호 설계는 아래 데이터시트 원문 위치에 근거합니다.

| 안전 항목 | 채택 부품 / 대상 | 확인된 정격 사양 | 데이터시트 원문 위치 (쪽 · 절 · 표 · 그림 번호) | 미확인 / 주의 사항 |
|---|---|---|---|---|
| **CT 정격** | `PZEM-004T-100A` 외부 분리형 CT | 측정 전류 **0~100 A AC** (전압 입력 80~260 V AC, 최대 유효전력 23 kW, 시동 전류 0.02 A) | `PZEM-004T v3.0 User Manual` **p. 1 `Overview`, p. 1 `Section 1.2 (1.2.1~1.2.2)`**, 결선도 **p. 7 `Section 4, Picture 4.2`** | CT 2차측 개방 통전 금지(유도 고전압 위험) |
| **갈바닉 절연** | `PZEM-004T v3.0` 내부 옵토커플러 | AC 계측부(`MEASUREMENT SYSTEM`)와 5V 수동 TTL 인터페이스(`TTL INTERFACE`) 간 **옵토커플러 절연(`OPTOCOUPLER ISOLATION`)** | `PZEM-004T v3.0 User Manual` **p. 6 `Section 3, Picture 3.2 (PZEM-004T-100A Functional block diagram)`**, 외부 5V 급전 구조 **p. 7 `Section 5.1`** | **절연 내전압(`kV rms`) 수치는 매뉴얼 전 7쪽에 미기재 `(미확인 — 제조사 비공개)`** → 절연 하이박스 밀폐 및 AC 통전 중 PC USB 직결 금지 필수 |
| **과전류 퓨즈 (기존)** | `ORISEL 50F` (`5×20mm` 2A 유리관 퓨즈) | 정격 **250 V AC / 2.0 A**, 차단용량(`I.R AC`) **35 A**, 속단(`Fast-Acting`, `IEC STD. 60127-2`: `2.1 In` ≤30분, `2.75 In` 50 ms~2 s, `4 In` 10~300 ms, `10 In` ≤20 ms), 인증 `VDE / cURus(E126056) / KC(SH05005-6035A) / PSE / CCC` | `ORISEL 50F / 52F Type Datasheet (Aug. 2020)` **p. 1 좌측 하단 `Ordering Information` 표 (`2.0A` 행)**, **p. 1 좌측 중단 `Electrical Characteristics` 표**, **p. 1 좌측 중단 `Approvals`**, **p. 1 우측 상단 `Mechanical Dimension` 도면** | **차단용량 `35A`는 콘센트 단락 전류보다 작을 수 있음** → 아래 `55T` 세라믹 `1,500A`급 후보와 비교해 전기 안전 담당자 최종 선택 |
| **과전류 퓨즈 (고차단용량 후보)** | `ORISEL 55T` (`5×20mm` 2A 세라믹 퓨즈) | 정격 **250 V AC / 2.0 A**, 차단용량(`I.R AC`) **`1,500 A`**, 지연형(`Time Lag`, `IEC STD. 60127-2`: `1.5 In` ≥1 hr, `2.1 In` ≤30 min, `2.75 In` 750 ms~80 s, `4 In` 95 ms~5 s, `10 In` 10~150 ms), 동작 온도 `-55~+125 °C`, 치수 `5.1(+0.5,-0.1)×20.0±0.5 mm`, 인증 `VDE(40016571) / cURus(E126056) / KC(SH05005-6022B~6025B) / PSE / CCC` | `ORISEL 55T / 56T Type Datasheet (Aug. 2020)` **p. 1 좌측 하단 `Ordering Information` 표 (`55T/56T 2.0A` 행)**, **p. 1 좌측 중단 `Electrical Characteristics` 표 (`1A~3.15A` 열)**, **p. 1 좌측 중단 `Approvals`**, **p. 1 우측 상단 `Mechanical Dimension` 도면** | 지연형(`T`) 특성. 속단형(`F`) 세라믹 1,500A급(`Littelfuse 216`, `ORISEL 55F`) 및 `Eaton Bussmann S505-2-R`(지연형)은 PDF 403·국내가 `(미확인)`. **최종 선택은 전기 안전 담당자 확인 필수** |
| **퓨즈홀더 정격** | 패널형 유리관 퓨즈홀더 `R3-11` (`[SCI]`) | 정격 **250 V AC / 10 A** (`5×20mm` 카트리지 퓨즈용), 본체 페놀 성형 수지(`PMC`) | 디바이스마트 [`R3-11` 공식 상품 규격](https://www.devicemart.co.kr/goods/view?no=35331) (`10A 250VAC / 20mm 퓨즈용`), 재질 시험성적서 `퓨즈홀더 R3-11 RoHS.pdf` **p. 16 (`PMC PHENOLIC MOLDING COMPOUND`)** | `55T` 세라믹(`5×20mm`)과 물리·전압·전류 정격상 장착 가능. 단, **`IEC 60127-6` 인증·허용 소비전력(`W`)·`1,500A` 단락 사고 시 홀더 내열/아크 안전 정격·내전압(`kV`)은 공개 자료 미기재 `(미확인)`** → 전기 안전 담당자 확인 필수 |
| **릴레이 정격 *(본 BOM 미사용 · 주의 근거)*** | 아두이노용 보급형 릴레이 `Songle SRD-05VDC-SL-C` | **인증 표기(p. 1 4장)**: `TUV R9933789: 10A/240VAC 28VDC`, `UL/cUL E167996: 10A/125VAC 28VDC`, `CCC: 7A/240VDC · 10A/250VDC` *(표기 그대로 기재)*. **접점 정격표(p. 2 7장 `FORM C`)**: 저항부하(`cosΦ=1`) `7A 240VAC / 10A 125VAC`, **유도부하(`cosΦ=0.4, L/R=7ms`) `3A 120VAC`만 규정(220~240VAC 모터 유도부하 정격 없음)**; 내전압: 코일-접점 `1500VAC 1분`, 접점 간 `1000VAC 1분` | `Songle SRD Relay Datasheet` *(유통사 Handsontec 사본)* **p. 1 `Section 4 RATING`**, **p. 2 `Section 7 CONTACT RATING` 표 (`FORM C` 열)**, **p. 2 `Section 8 PERFORMANCE` 표 (`Dielectric Strength` 행)** | **본 테스트베드 BOM은 비침습 안전을 위해 AC 릴레이를 사용하지 않음.** 향후 `comp_off` 실물 실험 시 저가 `SRD` PCB 릴레이 직결은 접점 용착·화재 위험이 있으므로 금지(`safety.md` 3장) |

---

## 3. `docs/interfaces.md` 10초 발행 주기 및 1 Hz 샘플링 충족 여부 검증

`docs/interfaces.md` 5장의 요구사항은 **1 Hz 샘플링 → 10초 구간 평균 `tele` 발행(`TELE_PERIOD_S = 10`) → 탐지기 UTC 1분 구간 재집계**입니다.

### 3.1 PZEM-004T v3.0 타이밍 검증: **충분히 감당 가능**

- **전송 시간 이론값** (Modbus-RTU `0x04` 레지스터 10개 일괄 읽기 기준, 매뉴얼 p. 3~4 `Section 2.3`):
  - 요청 프레임 8바이트 + 응답 프레임 25바이트 = 33바이트 → 9,600 bps, 8N1 기준 약 `34.4 ms`.
- **실용 폴링**: 내부 RMS 산출 지연을 포함한 실용 폴링 간격(약 **200 ms ~ 1 s**)에서 **1 Hz(1,000 ms) 폴링으로 10초당 10회 샘플링 평균**을 내는 데 충분한 여유가 있습니다.

### 3.2 PZEM-004T v3.0 정확도 검증: **컴프레서 가동 시 적합, 유휴 대기전력 주의**

- **규약 소수점 정합성**: `docs/interfaces.md` 4장의 전력 `W` 소수점 1자리 규격이 매뉴얼 p. 1 `Section 1.3.3` 분해능 **0.1 W**와 일치합니다.
- **유휴 상태(`idle`) 하한 주의**: 매뉴얼 p. 1 `Section 1.2.2` 및 `1.3.2`에 따라 100A CT 모델의 시동 전류는 **0.02 A**, 시동 유효전력은 **0.4 W**입니다. 소형 냉장고의 대기전력이 수 W 이하일 때 저전류 구간 감도를 높이려면 상용 플러그형 전력계와 대조하거나, CT 코어에 `L`선을 **`N`회 관통 감기**로 감도를 높일 수 있습니다. 단, **① 펌웨어에서 `I`, `W`, `Wh` 측정값을 반드시 `N`으로 나누어 보정**해야 하며, **② AC 220V 측 작업이므로 반드시 사람이 전원 플러그를 완전히 뽑은 상태에서 안전 수칙([`safety.md`](safety.md))에 따라 직접 수행**해야 합니다.

### 3.3 DS18B20 타이밍 검증: **비동기 변환 필수**

- 12비트 최대 변환 시간 **750 ms** 동안 블로킹 대기하지 않도록, 펌웨어(#4/#23)에서는 비동기 변환 요청 후 다음 1 Hz 틱에서 읽는 구조를 사용합니다.

### 3.4 냉매와 `Te` / `P` 환산 메모

- 시뮬레이션(`simulation/config.py`)의 압력 모델은 **R-134a 근사식**이나, 삼성 `RT25FARADWW`([삼성전자 공식 사양](https://www.samsung.com/sec/support/model/RT25FARADWW/): **`R-600a` 확인**) 및 캐리어 `KRFT-200ATMSW`(`R600a`)처럼 국내 소형 냉장고 다수는 **R600a(이소부탄)**를 사용합니다(그 외 소형 후보 `KRFO-047ABPWO`, `WC-15`, `HRP266MDWE`의 냉매 종류·봉입량은 공개 웹 사양서 미기재로 실물 명판 확인 전 `(미확인)`).
- 실물에서는 압력 대신 **`Te`(증발기 배관 표면 온도)를 직접** 계측하며, `P`(kPa) 환산이 필요할 경우 실물 명판에서 확인한 냉매의 포화 압력-온도 곡선을 사용해야 합니다.
