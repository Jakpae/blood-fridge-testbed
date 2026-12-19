# 전력 노드

[핀맵 2절](../../hardware/pinmap.md)과 [안전 수칙](../../hardware/safety.md)을 확인한다.
저전압 통신부에서 PZEM-004T v3 TX를 BSS138 변환기를 거쳐 GPIO16(RX2)에,
RX를 변환기를 거쳐 GPIO17(TX2)에 연결한다. Serial2는 9600 8N1 Modbus RTU를 쓴다.
변환기 LV는 3V3, HV는 5V, 저전압 GND는 공통이다. 외기용 DS18B20의 DATA는 GPIO25,
풀업은 DATA와 3V3 사이 4.7 kΩ, VDD는 3V3, GND는 공통 GND다. AC 측 작업은 다루지 않는다.

[공통 설정](../README.md)에 따라 src/secrets.h를 만들고 MQTT_FR01_PWR와 BFT_KEY_LAB01_FR01_PWR에
해당하는 값을 설정한다. 이 폴더에서 PlatformIO로 빌드하고 USB로 업로드한다.

```sh
pio run
pio run -e tls
pio run -e tls -t upload
pio device monitor -b 115200
```

격리망 1883 실험은 업로드 명령에서 tls를 esp32로 바꾼다. HMAC OK와 게이트웨이의 pwr/tele 판정,
W·V·I·PF·Wh·Ta 필드 및 센서 미연결 시 null 처리를 확인한다. 보드 없는 테스트는 공통 문서를 따른다.
