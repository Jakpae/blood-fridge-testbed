# 전력 노드

[핀맵 2절](../../hardware/pinmap.md)과 [안전 수칙](../../hardware/safety.md)을 확인한다.
저전압 통신부에서 PZEM-004T v3 TX를 BSS138 변환기를 거쳐 GPIO16(RX2)에,
RX를 변환기를 거쳐 GPIO17(TX2)에 연결한다. Serial2는 9600 8N1 Modbus RTU를 쓴다.
변환기 LV는 3V3, HV는 5V, 저전압 GND는 공통이다. AC 측 작업은 다루지 않는다.

## 외기 온도 Ta

테스트베드의 전원을 끄고 선택한 센서 하나를 연결한다. 두 센서 모두 전원은 3V3, GND는 공통 GND다.

| 센서 | 신호선 | 풀업 | 1883 환경 | TLS 환경 |
| --- | --- | --- | --- | --- |
| DS18B20 (기본) | GPIO25 ↔ DATA | DATA와 3V3 사이 4.7 kΩ | `esp32` | `tls` |
| SHT31 (DFRobot SEN0331) | GPIO21 ↔ SDA, GPIO22 ↔ SCL | V1.0 모듈에 각 10 kΩ 내장 | `sht31` | `sht31-tls` |

[SEN0331 V1.0 회로도](https://dfimg.dfrobot.com/wiki/21163/SEN0331_sht31-digital-temperature-humidity-sensor_schematics_V1.0.pdf)에서
R1과 R2가 각각 SCL과 SDA를 VDD로 당긴다. R3는 ADDR을 VDD로 당긴다.
[DFRobot 예제](https://wiki.dfrobot.com/sen0331/docs/21259)의 기본 주소는 `0x45`다.
ADDR이 GND에 연결된 모듈은 [platformio.ini](platformio.ini)의 `[env:sht31]`에서
`-DBFT_SHT31_ADDR=0x45`를 `-DBFT_SHT31_ADDR=0x44`로 바꾼 뒤 다시 빌드한다.
`sht31-tls`도 이 값을 사용한다. 다른 모듈은 해당 제품의 주소와 풀업 구성을 별도로 확인한다.

## 빌드와 업로드

[공통 설정](../README.md)에 따라 src/secrets.h를 만들고 MQTT_FR01_PWR와 BFT_KEY_LAB01_FR01_PWR에
해당하는 값을 설정한다. 이 폴더에서 PlatformIO로 빌드한다.

```sh
pio run             # 기본 tls (8883)
pio run -e esp32    # EXP-C 평문 비교 (1883)
pio run -e sht31    # EXP-C 평문 비교 (1883)
pio run -e sht31-tls
```

USB로 올릴 때도 표에서 선택한 환경을 명시한다. 다음은 SHT31과 TLS를 함께 쓰는 예다.

```sh
pio run -e sht31-tls -t upload
pio device monitor -b 115200
```

## 측정과 결측 처리

- 매초 측정을 요청하고 공통 루프가 750 ms 이상 지난 뒤 읽는다. SHT31은 ESP32 내장 `Wire`로
  100 kHz에서 단발 명령 `0x2400`을 보낸다. 클록 스트레칭은 사용하지 않는다.
  [Sensirion 데이터시트 4장](https://sensirion.com/media/documents/213E6A3B/63A5A569/Datasheet_SHT3x_DIS.pdf)에 따라
  온도와 습도 워드의 CRC를 각각 검사한다. 습도는 발행하지 않는다.
- 요청과 읽기에 각각 20 ms 시간 제한을 둔다. 무응답, 시간 초과, 짧은 응답, CRC 오류가 발생하면
  이번 표본은 `NaN`으로 처리한다. 실패한 요청의 이전 값은 사용하지 않는다. 전송 시간 초과나
  불완전한 수신 후에는 다음 요청에서 버스를 다시 초기화한다. 센서가 다시 응답하면 자동으로 측정에 복귀한다.
- 전력 측정과 MQTT 전송은 계속한다. UTC 10초 구간의 유효한 온도만 평균해 `Ta`를 °C 단위로
  소수점 둘째 자리까지 반올림한다. 유효값이 하나도 없으면 `"Ta":null`을 보낸다.

## 전력 측정 시점

온도 변환 요청 직후 750 ms 대기를 시작하고 그동안 Modbus를 읽는다.
[PZEM 라이브러리 1.1.2](https://github.com/mandulaj/PZEM-004T-v30/blob/v1.1.2/src/PZEM004Tv30.cpp)의
수신 루프는 100 ms 시간 제한을 두며 성공 뒤 200 ms 동안 결과를 재사용한다.
전압 읽기 실패 시 나머지 전력 항목도 건너뛴다. 100 ms는 수신 루프의 기준이며 UART 송신,
센서 처리, 스케줄링까지 포함한 전체 소요 시간의 상한은 아니다.
[직렬 로그의 구간 폐기율](../README.md#측정-지연과-구간-폐기율)을 정상 동작과
센서 무응답, Wi-Fi 재접속 상황에서 각각 기록한다.

## 확인

[호스트 테스트](../README.md#하드웨어-없는-검사)로 변환과 오류 처리를 확인한다.
실물 테스트베드에서는 시리얼의 HMAC OK와 게이트웨이의 `pwr/tele` 판정, W·V·I·PF·Wh·Ta 필드를 확인한다.
센서가 응답하지 않는 구간에도 10초마다 전력 데이터가 도착하는지, 응답이 돌아온 뒤 `Ta`가
다시 숫자로 기록되는지 확인한다.
