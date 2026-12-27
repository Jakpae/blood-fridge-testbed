# ESP32 보안 전송 비용 측정 (EXP-C)

ESP32 개발 보드 한 대와 USB 데이터 케이블만 준비한다. 센서와 220V 배선은 쓰지 않는다. 실제 게이트웨이에 연결하지 않는다. 브로커와 분석 명령은 network/experiments/README.md의 ESP32 절 참고.

## 실행

1. 시험망의 Wi-Fi와 SNTP 서버를 준비한다. 아래 복사 명령은 처음 한 번만 실행한다.
2. 새 파일에 Wi-Fi 정보, 시험 브로커 주소(기본 10.42.0.1), 시험 전용 비밀번호, 서버 인증서를 검증할 CA의 PEM 문자열과 SNTP 주소를 넣는다. 주소는 인증서와 일치해야 한다. 예시 설정으로도 빌드되지만 실행하면 멈춘다. 평문 모드에서는 비밀번호도 평문으로 전송되므로 다른 계정을 재사용하지 않는다.

```sh
cp firmware/bench/src/secrets.example.h firmware/bench/src/secrets.h
```

저장소 루트에서 PlatformIO로 빌드한 뒤 업로드하고 115200 baud로 저장한다.

```sh
pio run -d firmware/bench
pio run -d firmware/bench -t upload
pio device monitor -d firmware/bench > bench.log
```

모니터를 연 뒤 보드의 EN을 눌러 처음부터 기록한다. Wi-Fi와 SNTP는 각각 30초까지 기다린다. 이 단계나 HMAC 자체 시험에서 실패하면 이유를 출력하고 멈춘다. 정상 실행은 BENCH,meta로 시작한다. 기본 설정에서 모두 성공하면 마지막 줄은 `BENCH,done,220,20000,8,0`이다. 기록을 확인한 뒤 Ctrl+C로 종료한다. 전력 구간만 6분이며 PUBACK이 평균 10 ms라면 발행에 약 3분 30초가 더 든다. 접속과 시리얼 출력까지 포함해 15분 이상을 예상한다. 무선 환경에 따라 더 길어질 수 있다.

## 측정 방법

클라이언트 ID와 계정은 모두 bench다. env 형식의 합성값(T 4.12, Te -8.4)을 bench/v1/esp32로 보낸다. plain과 hmac은 1883, tls와 hmac_tls는 8883을 쓴다. hmac과 hmac_tls만 부팅 때 만든 임시 키로 서명 봉투를 만든다. 브로커는 서명을 검사하지 않는다.

platformio.ini의 build_flags에서 시드(기본 2026), 회차와 건수, 전력 구간 길이와 간격을 바꾼다. 회차마다 네 모드의 순서를 섞는다.

- persistent는 5회 반복한다. 매번 새로 접속하고 50건을 예열한 뒤 1,000건을 한 건씩 QoS 1로 발행한다. PUBACK을 받은 뒤 다음 건을 보낸다. 표본당 정적 RAM 16바이트를 쓴다.
- reconnect는 50회 접속 후 바로 끊는다. 매번 새 TLS 클라이언트를 만들어 세션을 재사용하지 않는다.
- power는 모드별로 접속을 유지하며 idle 30초 동안 MQTT 루프만 돌리고 paced 60초 동안 100 ms 간격으로 발행한다. 앞 건이 늦어지면 완료를 기다리므로 마지막 응답까지 구간이 늘어날 수 있다. GPIO 4는 paced 동안만 HIGH다. 전류계 기록과 맞출 때 이 신호와 phase 줄의 부팅 후 시작·종료 시각(ms), 성공 건수를 쓴다. 전류 자체는 보드에서 측정하지 않는다.

connect_us는 TCP 시작부터 CONNACK까지이며 TLS에서는 CA 문자열 파싱과 핸드셰이크도 포함한다. min_free_heap은 부팅 이후 최솟값이다. encode_us는 본문과 봉투 생성, sign_us는 signBody 호출만 잰다. puback_us는 발행 호출부터 PUBACK까지로 무선 왕복과 브로커 처리 시간도 들어간다. payload_bytes는 MQTT 페이로드만 센다.

접속과 PUBACK은 각각 10초를 한도로 둔다. TLS에서는 TCP와 핸드셰이크에 각각 5초를 배정한다. 모드가 끝나면 모아 둔 줄을 출력한다. 실패 시에도 앞서 성공한 표본과 진행한 전력 구간을 출력하고 fail을 남긴 뒤 다음 모드로 넘어간다. fail이 있는 전력 구간은 단축됐을 수 있다.

## 보드 없이 시험

Linux에서 g++와 mbedTLS 개발 패키지를 설치하고 순서 재현성과 여섯 종류의 출력 줄을 확인한다.

```sh
g++ -std=c++11 -Ifirmware/common firmware/tests/host.cpp -lmbedcrypto -o /tmp/bench-host
/tmp/bench-host
```
