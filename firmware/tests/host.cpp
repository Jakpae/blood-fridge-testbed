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

static void testSamplingDelays() {
    // 매 구간의 다섯 번째 초만 늦춘다. 보드에서 관측한 분포가 아니다.
    Window w;
    unsigned oldDropped = 0, emitted = 0;
    for (int period = 0; period < 100; ++period) {
        const uint32_t delayUs = period < 75 ? 0 : period < 85 ? 120001 :
                                 period < 95 ? 250000 : 250001;
        if (delayUs > 120000) ++oldDropped;
        for (int i = 0; i < 10; ++i) {
            const int sec = period * 10 + i;
            if (w.ready(sec)) ++emitted;
            const bool active = w.begin(sec, i == 4 ? delayUs : 0);
            assert(active == (i < 4 || delayUs <= 250000));
        }
    }
    assert(oldDropped == 25 && w.dropped == 5 && w.finished == 95 && emitted == 95);
    printf("synthetic windows=100 old_dropped=%u dropped=%u\n", oldDropped, unsigned(w.dropped));

    Window edge;
    assert(!edge.begin(9, 300000)); // 부팅 직후의 부분 구간 제외
    assert(edge.begin(10, 120000));
    assert(!edge.begin(10, 300000) && !edge.begin(9)); // 중복·역행
    assert(!edge.begin(12)); // 빠진 초
    assert(!edge.begin(13, 300000) && edge.dropped == 1);
    for (int sec = 20; sec < 30; ++sec) assert(edge.begin(sec));
    assert(edge.ready(30));
    assert(!edge.begin(30, 250001)); // 직전 완성 구간에는 영향이 없다.
    assert(edge.finished == 1 && edge.dropped == 2);
    for (int sec = 40; sec < 50; ++sec) assert(edge.begin(sec));
    assert(!edge.ready(51) && !edge.begin(51));
    assert(edge.finished == 1 && edge.dropped == 3);
    assert(edge.begin(60, 250000));
}

#include "../bench/src/bench.h"

static void testBench() {
    using namespace bench;
    bool varied = false;
    for (unsigned i = 1; i <= 56; ++i) {
        Order modes = shuffleModes(2026, i);
        assert(modes == shuffleModes(2026, i));
        varied |= modes != shuffleModes(2026, 1);
        unsigned seen = 0;
        for (Mode mode : modes) seen |= 1u << mode;
        assert(seen == 15);
    }
    assert(varied);
    Row r{2, 3, Both};
    assert(!strcmp(meta("fw", 240, "sdk", 2026, -55).value, "BENCH,meta,1,fw,240,sdk,2026,-55"));
    assert(!strcmp(conn(r, "persistent", 40, 30, 20).value, "BENCH,conn,persistent,2,3,hmac_tls,40,30,20"));
    assert(!strcmp(msg(r, 5, {180, 15, 25, 35}).value, "BENCH,msg,2,3,hmac_tls,5,180,15,25,35"));
    assert(!strcmp(phase(r, "paced", {1, 61, 4}).value, "BENCH,phase,2,3,hmac_tls,paced,1,61,4"));
    assert(!strcmp(fail(r, "power", "loop").value, "BENCH,fail,power,2,3,hmac_tls,loop"));
    assert(!strcmp(done({220, 20000, 8, 0}).value, "BENCH,done,220,20000,8,0"));
}

int main() {
    testBench();
    testSamplingDelays();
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
