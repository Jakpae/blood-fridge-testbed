#pragma once
#include <math.h>
#include <stdint.h>

// SHT3x-DIS 데이터시트 4장. 전력 노드 전용 I2C 버스를 사용한다.
// https://sensirion.com/media/documents/213E6A3B/63A5A569/Datasheet_SHT3x_DIS.pdf
template<class Bus, int Address>
class Sht31 {
    static_assert(Address == 0x44 || Address == 0x45, "SHT31 주소는 0x44 또는 0x45");
    Bus &bus;
    bool ready = false;
    bool pending = false;

    static bool validWord(const uint8_t *word) {
        uint8_t crc = 0xff;
        for (int i = 0; i < 2; ++i) {
            crc ^= word[i];
            for (int bit = 0; bit < 8; ++bit)
                crc = (crc & 0x80) ? (crc << 1) ^ 0x31 : crc << 1;
        }
        return crc == word[2];
    }

    void resetBus() {
        bus.end();
        ready = false;
    }

public:
    explicit Sht31(Bus &wire) : bus(wire) {}

    void begin() {
        ready = bus.begin(21, 22, 100000);
        if (ready) bus.setTimeOut(20); // 전송당 20 ms, 센서 응답을 무한 대기하지 않는다.
    }

    void request() {
        pending = false;
        if (!ready) begin();
        if (!ready) return;
        // 단발 측정, 높은 반복성, 클록 스트레칭 없음. 공통 루프에서 나중에 읽는다.
        const uint8_t command[] = {0x24, 0x00};
        bus.beginTransmission(Address);
        const bool written = bus.write(command, sizeof command) == sizeof command;
        const uint8_t status = bus.endTransmission();
        pending = written && status == 0;
        if (status == 5) resetBus(); // ESP32 Wire 시간 초과. 다음 초에 재초기화한다.
    }

    float read() {
        if (!pending) return NAN;
        pending = false;
        uint8_t data[6];
        if (bus.requestFrom(uint8_t(Address), uint8_t(sizeof data)) != sizeof data) {
            resetBus();
            return NAN;
        }
        for (auto &byte : data) {
            const int value = bus.read();
            if (value < 0) return NAN;
            byte = uint8_t(value);
        }
        // 두 워드의 CRC를 따로 검사하고 온도만 사용한다.
        if (!validWord(data) || !validWord(data + 3)) return NAN;
        const uint16_t raw = (uint16_t(data[0]) << 8) | data[1];
        return -45.0f + 175.0f * raw / 65535.0f;
    }
};
