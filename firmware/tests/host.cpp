#include <cassert>
#include "history.h"
#include "../power-node/src/sht31.h"

struct FakeWire {
    // 0x6666은 25 °C, 0xBEEF의 CRC 0x92는 데이터시트 예제다.
    uint8_t frame[6] = {0x66, 0x66, 0x93, 0xbe, 0xef, 0x92};
    bool available = true;
    int address = 0x45, starts = 0, reads = 0, index = 0, timeout = 0;
    uint8_t status = 0, length = 6;

    bool begin(int sda, int scl, int hz) {
        assert(sda == 21 && scl == 22 && hz == 100000);
        ++starts;
        return available;
    }
    void setTimeOut(int ms) { timeout = ms; }
    void end() { timeout = 0; }
    void beginTransmission(int addr) { assert(addr == address && timeout == 20); }
    size_t write(const uint8_t *bytes, size_t size) {
        assert(size == 2 && bytes[0] == 0x24 && bytes[1] == 0);
        return size;
    }
    uint8_t endTransmission() { return status; }
    uint8_t requestFrom(uint8_t addr, uint8_t count) {
        assert(addr == address && count == 6 && timeout == 20);
        ++reads;
        index = 0;
        return length;
    }
    int read() { return index < length ? frame[index++] : -1; }
};

static void testSht31() {
    FakeWire wire;
    Sht31<FakeWire, 0x45> sensor(wire);
    sensor.begin();
    sensor.request();
    assert(sensor.read() == 25.0f);
    assert(isnan(sensor.read())); // 이전 측정값을 재사용하지 않는다.

    Mean ta;
    char value[16];
    wire.frame[2] ^= 1;
    for (int second = 0; second < 10; ++second) {
        sensor.request();
        const float sample = sensor.read();
        assert(isnan(sample));
        ta.add(sample);
    }
    ta.format(value, sizeof value);
    assert(!strcmp(value, "null"));
    wire.frame[2] ^= 1;
    wire.frame[5] ^= 1;
    sensor.request();
    assert(isnan(sensor.read()));
    wire.frame[5] ^= 1;

    const int reads = wire.reads;
    wire.status = 2; // 센서 분리로 주소 응답 없음
    sensor.request();
    assert(isnan(sensor.read()));
    wire.status = 5; // 버스 시간 초과
    sensor.request();
    assert(isnan(sensor.read()) && wire.timeout == 0);
    wire.available = false;
    sensor.request();
    assert(isnan(sensor.read()) && wire.reads == reads);
    wire.available = true;
    wire.status = 0;
    wire.length = 3;
    sensor.request();
    assert(isnan(sensor.read()));
    wire.length = 6;
    sensor.request();
    assert(sensor.read() == 25.0f && wire.starts == 4);

    FakeWire alternate;
    alternate.address = 0x44;
    Sht31<FakeWire, 0x44> other(alternate);
    other.request();
    Mean mixed;
    mixed.add(other.read());
    mixed.add(NAN);
    alternate.frame[0] = 0x40;
    alternate.frame[1] = 0;
    alternate.frame[2] = 0x08;
    other.request();
    const float cold = other.read();
    assert(fabs(cold + 1.24933f) < 0.0001f);
    mixed.add(cold);
    mixed.format(value, sizeof value);
    assert(!strcmp(value, "11.88"));
}

int main() {
    testSht31();
    assert(selfTest());
    Mean mean;
    char value[16];
    mean.format(value, sizeof value);
    assert(!strcmp(value, "null"));
    mean.add(NAN);
    mean.add(-8.3);
    mean.add(-8.5);
    mean.format(value, sizeof value);
    assert(!strcmp(value, "-8.4"));

    Window w;
    assert(!w.begin(47));
    for (int t = 50; t < 110; ++t) {
        assert(w.begin(t));
        assert(!w.begin(t));
        assert(w.start == t / 10 * 10);
        assert(w.complete() == (t % 10 == 9));
    }
    assert(!w.begin(111));
    assert(!w.begin(109));
    assert(w.begin(120));

    History ring;
    Frame f{};
    for (unsigned n = 0; n <= 360; ++n) {
        f.seq = n;
        f.ts = n * 10000;
        ring.push(f);
    }
    ring.ack(0);
    assert(ring.peek(3600000, f) && f.seq == 1);
    ring.ack(1);
    assert(ring.peek(3600000, f) && f.seq == 2);
    assert(!ring.peek(7200001, f));
    puts("HMAC OK, UTC OK, FIFO OK, SHT31 OK");
}
