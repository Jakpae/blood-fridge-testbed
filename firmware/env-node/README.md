# 환경 노드

[핀맵 3.1절](../../hardware/pinmap.md)에 따라 DS18B20 두 개를 독립 버스로 연결한다.
T의 DATA는 GPIO25, Te의 DATA는 GPIO26이다. 각각 DATA와 3V3 사이에 4.7 kΩ 풀업을 두고
VDD는 3V3, GND는 공통 GND로 연결한다. 기생 전원은 사용하지 않는다.

[공통 설정](../README.md)에 따라 src/secrets.h를 만들고 MQTT_FR01_ENV와 BFT_KEY_LAB01_FR01_ENV에
해당하는 값을 설정한다. 이 폴더에서 PlatformIO로 빌드하고 USB로 업로드한다.

```sh
pio run             # 기본 tls (8883)
pio run -e esp32    # EXP-C 평문 비교 (1883)
pio run -e tls -t upload
pio device monitor -b 115200
```

격리망 1883 실험은 업로드 명령에서 tls를 esp32로 바꾼다. HMAC OK와 게이트웨이의 env/tele 판정,
두 센서의 개별 결측 처리를 확인한다. 보드 없이 실행할 테스트는 공통 문서를 따른다.

기본값에서 시연 모드는 꺼져 있다. `pio run -e demo -t upload`는 BFT_DEMO_TAMPER를 켜고 합성 T와
1.5°C 오프셋을 적용한 값을 직렬 모니터에만 출력한다. 센서, 서명 키, 네트워크를 사용하지 않는다.
