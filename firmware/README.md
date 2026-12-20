# ESP32 테스트베드 노드

전력과 환경에 ESP32-DevKitC V4를 한 대씩 사용한다. 실제 혈액 보관 장비에는 연결하지 않는다.
[전력](power-node/README.md)과 [환경](env-node/README.md)의 배선과 빌드 절차를 따른다.

## 설정

각 프로젝트에서 src/secrets.example.h를 src/secrets.h로 복사한다. 이 파일과 빌드 산출물을 공유하지 않는다.
Wi-Fi 정보와 해당 노드의 MQTT 비밀번호, 32바이트 HMAC 키의 64자리 hex를 넣는다.
common/config.h에서 사이트, 냉장고, 게이트웨이와 NTP 주소를 실험망에 맞춘다.
기본 계정은 fr01-pwr 또는 fr01-env이고 클라이언트 ID에 사이트도 포함한다.
사이트와 냉장고 ID에는 영숫자, 밑줄, 하이픈만 쓴다.
TLS 빌드에는 게이트웨이의 공개 CA 인증서 PEM 전체를 BFT_CA_PEM에 넣는다.
여러 줄이면 줄바꿈을 \n으로 표기한 C 문자열을 쓴다. 인증서에 등록된 게이트웨이 주소를 사용한다.

## 동작

- 부팅 시 mbedTLS 고정 벡터 검사를 실행한다. 설정이 비어 있거나 NVS 카운터를 저장하지 못하면 중지한다.
  보드 교체나 NVS 초기화 전에는 게이트웨이에 저장된 카운터와 키를 확인한다.
- SNTP를 부팅 시 시작하고 1시간마다 동기화한다. 평문은 동기화 전 sync=false를 알린다.
  TLS는 인증서 시각 검사 때문에 최초 동기화 뒤 접속한다. 접속할 때마다 상태를 retain하고 LWT로 오프라인을 알린다.
- UTC 매초 변환을 요청한 뒤 750 ms 이상 지나면 결과를 읽는다. UTC :00부터 :50까지 10초 경계마다
  직전 구간의 평균을 전송한다. ts는 구간 시작 epoch ms다. 부팅 직후의 불완전한 구간과 누락된 초가 있는 구간은 버린다.
  센서별 유효값만 평균하며 전부 없으면 null이다. Wh는 누적값이므로 마지막 유효값을 사용한다.
- MQTT QoS 1 전송 확인까지 RAM에 최대 360건을 보관한다. 단절 중에도 측정하고 재접속 시 오래된 순서로 보낸다.
  1시간을 넘긴 값과 재부팅 전 대기열은 사라진다. 원래 ts와 seq를 유지하므로 게이트웨이 wall 모드는 30초 초과 표본을
  stale로 기록한다. 중복 전달은 replay가 될 수 있다.

## 하드웨어 없는 검사

firmware/에서 Python 3.12 이상과 C++11, mbedTLS 개발 패키지로 실행한다.

```sh
python -m pip install -r requirements.txt
python -m pytest -q tests
g++ -std=c++11 -Icommon tests/host.cpp -lmbedcrypto -o /tmp/bft-test
/tmp/bft-test
pio run -d env-node
pio run -d power-node
```

tests/test_vector.py는 emulator/tests/test_envelope.py와 같은 0x00부터 0x1f까지의 공개 시험 키와 body로
Python 표준 라이브러리 결과를 계산한다. tests/host.cpp는 실제 펌웨어의 본문 생성과 서명이 같은 태그를
만드는지 확인하고 결측, UTC 경계, 대기열 만료와 덮어쓰기도 검사한다.
