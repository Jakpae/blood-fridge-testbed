# ESP32 테스트베드 노드

전력과 환경에 ESP32-DevKitC V4를 한 대씩 사용한다. 실제 혈액 보관 장비에는 연결하지 않는다.
[전력](power-node/README.md)과 [환경](env-node/README.md)의 배선과 빌드 절차를 따른다.

## 설정

각 프로젝트에서 src/secrets.example.h를 src/secrets.h로 복사한다. 이 파일과 빌드 산출물을 공유하지 않는다.
Wi-Fi 정보와 해당 노드의 MQTT 비밀번호, 32바이트 HMAC 키의 64자리 hex를 넣는다.
common/config.h에서 사이트, 냉장고, 게이트웨이와 NTP 주소를 실험망에 맞춘다.
기본 계정은 fr01-pwr 또는 fr01-env이고 클라이언트 ID에 사이트도 포함한다.
사이트와 냉장고 ID에는 영숫자, 밑줄, 하이픈만 쓴다.
두 노드 모두 `pio run` 기본 환경은 `tls`(8883)다. 평문은 격리된 EXP-C 비교에서만 명시적으로 선택한다.
TLS 빌드에는 게이트웨이의 공개 CA 인증서 PEM 전체를 BFT_CA_PEM에 넣는다.
여러 줄이면 줄바꿈을 \n으로 표기한 C 문자열을 쓴다. 인증서에 등록된 게이트웨이 주소를 사용한다.

## 전력 노드 외기 온도 센서 선택

`firmware/`에서 빌드 환경을 하나 고른다. 한 빌드는 센서 하나만 읽는다.

| 센서 | 1883 빌드 | TLS 빌드 | 배선 |
| --- | --- | --- | --- |
| DS18B20 (기본) | `pio run -d power-node -e esp32` | `pio run -d power-node` | 3V3, GND, GPIO25 DATA와 3V3 사이 4.7 kΩ 풀업 |
| SHT31 (SEN0331) | `pio run -d power-node -e sht31` | `pio run -d power-node -e sht31-tls` | 3V3, GND, GPIO21 SDA, GPIO22 SCL |

SEN0331은 [제조사 예제](https://wiki.dfrobot.com/sen0331/docs/21259)에 따라 기본 주소 `0x45`를 쓴다.
`0x44`로 설정한 모듈은 [전력 노드 설정](power-node/README.md)의 주소 변경 절차를 따른다.
I2C 무응답·시간 초과·CRC 오류는 해당 초의 `Ta`만 결측으로 처리하고 다음 초에 다시 측정한다.
전력 측정과 MQTT 전송은 계속한다. 10초 동안 유효한 외기 온도가 없으면 `"Ta":null`을 보낸다.

## 동작

- 부팅 시 mbedTLS 고정 벡터 검사를 실행한다. 설정이 비어 있거나 NVS 카운터를 저장하지 못하면 중지한다.
  보드 교체나 NVS 초기화 전에는 게이트웨이에 저장된 카운터와 키를 확인한다.
- SNTP를 부팅 시 시작하고 1시간마다 동기화한다. 평문은 동기화 전 sync=false를 알린다.
  TLS는 인증서 시각 검사 때문에 최초 동기화 뒤 접속한다. 접속할 때마다 상태를 retain하고 LWT로 오프라인을 알린다.
- UTC 매초 변환을 요청한 뒤 750 ms 이상 지나면 결과를 읽는다. UTC :00부터 :50까지 10초 경계마다
  직전 구간의 평균을 전송한다. ts는 구간 시작 epoch ms다. 부팅 직후의 불완전한 구간과 누락된 초가 있는 구간은 버린다.
  센서별 유효값만 평균하며 전부 없으면 null이다. Wh는 누적값이므로 마지막 유효값을 사용한다.
- MQTT QoS 1 전송 확인을 기다리는 **1시간 버퍼(10초 표본 최대 360건)는 RAM에만 있어 재부팅하면 사라진다.**
  단절 중에도 측정하고 재접속 시 오래된 순서로 보낸다. 1시간을 넘긴 값은 버린다.
  원래 ts와 seq를 유지하므로 게이트웨이 wall 모드에서 30초 초과 3,600초 이하인 tele는
  late로 저장되고 3,600초를 초과하면 stale로 거부된다. 중복 전달은 replay가 될 수 있다.

## 측정 지연과 구간 폐기율

동기화 후 UTC 매초의 첫 루프에서 온도 변환을 요청한다. 요청을 시작할 때 그 초에
750 ms 이상의 변환 대기 시간이 남는지 검사한다. 초 경계에서 250 ms까지는 허용하고
250 ms를 넘거나 처리하지 못한 초가 있으면 해당 구간을 버린다. 센서 호출과 태스크 전환
시간은 별도로 걸리므로 실제 읽기가 다음 초로 넘어갈 수 있다. 누락된 초를 복제하지 않고
다음 UTC 10초 경계에서 다시 시작한다. 완성된 직전 구간은 새 구간의 지연과 별도로 처리한다.

전력 노드는 온도 변환 대기 중에 PZEM을 읽는다. Wi-Fi 재연결과 MQTT 응답 대기는 별도
태스크에서 처리한다. 전송 중에는 측정 루프와 공유하는 대기열 잠금을 잡지 않는다.
스케줄링 지연이나 센서 오류의 실제 영향은 보드에서 확인해야 한다.

시리얼에 판정 60회마다 부팅 이후 누적 `windows=… dropped=…`가 찍힌다.
폐기율은 `100 × dropped / windows`(%)다. windows는 시작 경계를 관측한 구간 중
완료 또는 폐기된 개수다. 최초 부분 구간, 통째로 건너뛴 구간, 센서별 결측과 MQTT 대기열
유실은 이 비율에 넣지 않는다. `status` 전송 형식은 유지한다.

호스트 시험은 100구간 각각의 다섯 번째 초에 0 ms 75회, 120.001 ms 10회,
250 ms 10회, 250.001 ms 5회를 적용한다. 기존 120 ms 기준은 25구간, 새 기준은
5구간을 폐기한다. 이 비율은 경계 검사용 합성 입력에만 해당한다.

## 하드웨어 없는 검사

firmware/에서 Python 3.12 이상과 C++11, mbedTLS 개발 패키지로 실행한다.

```sh
python -m pip install -r requirements.txt
python -m pytest -q tests
g++ -std=c++11 -Icommon tests/host.cpp -lmbedcrypto -o /tmp/bft-test
/tmp/bft-test
pio run -d env-node
pio run -d power-node
pio run -d power-node -e sht31
```

tests/test_vector.py는 emulator/tests/test_envelope.py와 같은 0x00부터 0x1f까지의 공개 시험 키와 body로
Python 표준 라이브러리 결과를 계산한다. tests/host.cpp는 실제 펌웨어의 본문 생성과 서명이 같은 태그를
만드는지 확인하고 결측, UTC 경계, 대기열 만료와 덮어쓰기도 검사한다.
가상 I2C 버스로 SHT31의 두 주소, 온도 변환, CRC 오류 구간의 `null`, 응답 누락과 복구도 검사한다.

## ESP32 보안 전송 비용 측정

[bench 실행 안내](bench/README.md)에 따라 ESP32 한 대로 EXP-C의 네 모드를 비교한다. 센서 없이 합성값을 시험 전용 브로커에만 보낸다.
