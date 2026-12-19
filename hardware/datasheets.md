# 주요 부품 데이터시트 및 사양 요약 (`datasheets.md`)

- **조사 날짜**: 2026-12-20
- **기준 규약**: [`docs/interfaces.md`](../docs/interfaces.md) v1 (1 Hz 샘플링 → 10초 평균 `tele` 발행 → 1분 구간 재집계)
- **표기 원칙**: 확인하지 못한 세부 수치는 `(미확인)`으로 표시합니다.

---

## 1. 데이터시트 및 공식 문서 링크

| 부품 | 제조사 | 데이터시트 / 공식 매뉴얼 URL | 조사 날짜 | 비고 |
|---|---|---|---|---|
| **ESP32-WROOM-32D** | Espressif | [ESP32-WROOM-32D & 32U Datasheet (PDF)](https://www.espressif.com/sites/default/files/documentation/esp32-wroom-32d_esp32-wroom-32u_datasheet_en.pdf) | 2026-12-20 | DevKitC V4 탑재 모듈 |
| **PZEM-004T v3.0** | Peacefair | [User Manual (GitHub 미러)](https://github.com/pkarun/Blynk-PZEM-004T-v3.0-Multiple-device/blob/master/PZEM-004T-v3.0-User-Manual-Official.pdf) / [원본 문서 모음](https://github.com/im-0/pzem-004t-original-docs) | 2026-12-20 | 제조사 공식 사이트 직접 PDF URL `(미확인)` — 커뮤니티 아카이브 사본 링크 |
| **DS18B20** | Analog Devices (구 Maxim) | [DS18B20 Datasheet (PDF)](https://www.analog.com/media/en/technical-documentation/data-sheets/DS18B20.pdf) | 2026-12-20 | 방수 프로브·TO-92 공통 코어 IC |
| **SHT31 (SHT3x-DIS)** | Sensirion | [HT_DS_SHT3x_DIS.pdf (DigiKey 미러)](https://media.digikey.com/pdf/Data%20Sheets/Sensirion%20PDFs/HT_DS_SHT3x_DIS.pdf) / [Sensirion 다운로드 센터](https://www.sensirion.com/en/downloads/download-center) | 2026-12-20 | 선택/권장 외기 온도 `Ta` 센서 |
| **Raspberry Pi 5** | Raspberry Pi Ltd. | [Raspberry Pi 5 Product Brief (PDF)](https://datasheets.raspberrypi.com/rpi5/raspberry-pi-5-product-brief.pdf) | 2026-12-20 | 게이트웨이 SBC |

---

## 2. 부품별 핵심 사양 요약

### 2.1 PZEM-004T v3.0 (100A 외부 CT 모델)

| 항목 | 사양 |
|---|---|
| 통신 방식 | UART TTL (**5V 로직**, 옵토커플러 절연) / **Modbus-RTU** (9,600 bps, 8N1) |
| 지원 기능 코드 | `0x03`(Holding 읽기), `0x04`(Input 읽기), `0x06`(단일 쓰기), `0x41`(교정), `0x42`(전력량 리셋) |
| 전압 측정 범위 / 분해능 / 정확도 | 80~260 V AC / 0.1 V / **±0.5%** |
| 전류 측정 범위 / 분해능 / 정확도 | 0~100 A (외부 CT) / 0.001 A / **±0.5%** (시동 전류 **0.02 A**) |
| 유효전력 범위 / 분해능 / 정확도 | 0~23 kW / 0.1 W / **±0.5%** (시동 전력 **0.4 W**) |
| 누적 전력량 범위 / 분해능 / 정확도 | 0~9999.99 kWh / 1 Wh / **±0.5%** |
| 주파수 범위 / 분해능 / 정확도 | 45~65 Hz / 0.1 Hz / **±0.5%** |
| 역률 범위 / 분해능 / 정확도 | 0.00~1.00 / 0.01 / **±1.0%** |
| 응답/폴링 특성 | 폴링(요청-응답) 방식. 내부적으로 고주파 파형 샘플링으로 RMS 산출. 안정적 실용 폴링 간격 약 **200 ms ~ 1 s** (100~200 ms 미만 과도 폴링 시 9600 bps 포화 및 CRC/타임아웃 위험) |
| 절연 및 주의 | AC 측 ↔ TTL 측 옵토커플러 절연. TTL 핀은 **5V 기준**이므로 ESP32(3.3V) 연결 시 `BSS138` 레벨 시프터 필수 |

### 2.2 DS18B20

| 항목 | 사양 |
|---|---|
| 통신 방식 | **1-Wire** (데이터선 1가닥 + GND, 4.7kΩ 외부 풀업 저항 권장) |
| 전원 전압 | **3.0 V ~ 5.5 V** (본 설계는 3.3V 일반 전원 모드 사용, 기생 전원 미사용) |
| 측정 범위 | -55 °C ~ +125 °C |
| 정확도 | **±0.5 °C** (-10 °C ~ +85 °C 구간) |
| 분해능 (설정 가능) | 9~12비트 (기본 **12비트 = 0.0625 °C**) |
| 변환 시간 | 9비트 93.75 ms / 10비트 187.5 ms / 11비트 375 ms / **12비트 최대 750 ms** |

### 2.3 SHT31 (`SEN0331` / `SHT3x-DIS`, 권장 외기 `Ta` 센서)

| 항목 | 사양 |
|---|---|
| 통신 방식 | **I2C** (최대 1 MHz, 주소 `0x44` 또는 `0x45`) |
| 전원 전압 | 2.15 V ~ 5.5 V |
| 온도 정확도 | **±0.2 °C** (typ., 0 °C ~ 90 °C) |
| 습도 정확도 | **±2 %RH** (typ., 0 %RH ~ 100 %RH) |
| 비고 | 본 설계 `pwr/tele` v1에는 `Ta`(온도)만 포함. 습도 활용 시 별도 규약 제안(`interface-change`) 필요 |

### 2.4 ESP32-WROOM-32D

| 항목 | 사양 |
|---|---|
| 무선 | Wi-Fi 802.11 b/g/n (2.4 GHz), Bluetooth 4.2 / BLE |
| 로직 전압 | **3.3 V** (GPIO는 **5V 비허용**) |
| 하드웨어 제약 | Strapping(`0, 2, 5, 12, 15`), Flash(`6~11`), Input-only(`34, 35, 36, 39`), **ADC2(`0, 2, 4, 12~15, 25~27`)는 Wi-Fi 활성 시 아날로그 읽기 불가** |
| 암호화 / 시간 | `mbedTLS` HMAC-SHA256, NVS(`boot` 카운터 저장), SNTP 지원 (이슈 #4 요구사항 충족) |

### 2.5 Raspberry Pi 5 (4GB)

| 항목 | 사양 |
|---|---|
| SoC / RAM | Broadcom BCM2712 (4코어 Arm Cortex-A76, 2.4 GHz) / LPDDR4X-4267 4GB |
| 네트워크 | Gigabit Ethernet, 듀얼 밴드 802.11ac Wi-Fi, Bluetooth 5.0 |
| 전원 요구 | **USB-C 5V / 5A DC (USB PD 지원)**. 5V/3A 어댑터 사용 시 동작은 하나 USB 포트 총 전류가 600 mA로 제한되고 저전압 경고 가능 (공식 27W 5.1V/5A 사용 시 1.6 A까지 해제) |
| 기타 | 외장 배터리 지원 RTC, 물리 전원 버튼, PCIe 2.0 x1 (추후 NVMe SSD 확장 가능) |

---

## 3. `docs/interfaces.md` 10초 발행 주기 및 1 Hz 샘플링 충족 여부 검증

`docs/interfaces.md` 5장의 요구사항은 **1 Hz 샘플링 → 10초 구간 평균 `tele` 발행(`TELE_PERIOD_S = 10`) → 탐지기 UTC 1분 구간 재집계**입니다.

### 3.1 PZEM-004T v3.0 타이밍 검증: **충분히 감당 가능**

- **전송 시간 이론값** (Modbus-RTU `0x04` 레지스터 10개 일괄 읽기 기준):
  - 요청 프레임 8바이트 + 응답 프레임 25바이트 = 33바이트
  - 9,600 bps, 8N1(10비트/바이트) 기준 순수 전송 시간 = `33 × 10 / 9600 ≈ 34.4 ms`
- **실제 응답 지연 포함**: PZEM 내부 처리 지연을 더한 실용 폴링 간격이 약 **200 ms ~ 1 s** 범위이므로, **1 Hz(1,000 ms) 폴링으로 10초 동안 10회 샘플링해 평균을 내는 데 충분한 여유**가 있습니다.
- **권장 구현**: 10초 구간 내 10회 중 일부 타임아웃/CRC 오류가 발생하더라도 유효 샘플만으로 평균을 계산하고, 전원 노드의 연속 `Wh`는 마지막 유효값을 사용합니다.

### 3.2 PZEM-004T v3.0 정확도 검증: **컴프레서 가동 시 적합, 유휴 대기전력 주의**

- **규약 소수점 정합성**: `docs/interfaces.md` 4장은 전력 `W`를 소수점 1자리까지 요구하며, PZEM-004T의 분해능 **0.1 W**와 정확히 일치합니다.
- **유휴 상태(`idle`) 하한 주의**: 100A CT 모델의 **시동 전류는 0.02 A**(220 V 기준 피상전력 약 **4.4 VA**)이고 시동 유효전력은 **0.4 W**입니다.
  - 소형 컴프레서 냉장고가 대기 상태일 때 전력은 수 W 이하일 수 있어 0.02 A 부근에서 `I`, `PF`, `W`가 0으로 잘리거나 오차가 커질 수 있습니다.
  - **완화 방법**:
    1. 실물 도입 직후 플러그형 상용 전력계로 `idle`/`cool` 실측값과 PZEM 값을 비교·보정합니다.
    2. 소형 냉장고(정격 1 A 이하)만 계측할 경우, CT 코어에 L선을 **N회(예: 4~5회) 감고 펌웨어에서 `I`, `W`, `Wh`를 `N`으로 나누는 방법**으로 저전류 감도를 높일 수 있습니다(단, `safety.md`의 절연·과전류 기준을 지키고 펌웨어 스케일 계수 문서화 필수).

### 3.3 DS18B20 타이밍 검증: **비동기 변환 필수**

- 12비트 기본 분해능 변환 시간이 최대 **750 ms**입니다.
- **주의**: 1 Hz 루프에서 블로킹 대기(`delay(750)`)를 쓰면 MQTT 유지(keepalive), SNTP, PZEM 폴링, 링버퍼 재전송이 750 ms씩 멈추게 됩니다.
- **권장 구현**: 펌웨어(이슈 #4)에서는 `setWaitForConversion(false)` 패턴으로 변환 요청만 먼저 보내고, **750 ms 이후 다음 틱에서 읽기**를 수행하는 비동기 상태 머신을 사용하세요. (11비트 375 ms / 0.125°C로 낮춰도 `±0.5°C` 정확도 대비 충분함)
- **정확도 주의**: `±0.5 °C` 정확도를 감안해 `T`와 `Te`에 같은 규약(소수점 2자리)으로 보내더라도, 실제 물리 편차와 센서 간 오프셋(얼음물 0°C 기준 1점 교정 권장)을 실험 데이터 보정 시 반영합니다.
