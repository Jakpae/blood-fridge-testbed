#include <Arduino.h>
#if BFT_DEMO_TAMPER
// 합성 표본 전용 오프라인 시연. 네트워크와 키를 사용하지 않는다.
void setup() { Serial.begin(115200); }
void loop() {
    const float sample = 4.0f + 0.5f * sin(millis() / 5000.0f);
    Serial.printf("synthetic=%.2f offset=%.2f Te=-8.4\n", sample, sample + 1.5f);
    delay(1000);
}
#else
#define BFT_ROLE "env"
#include "probe.h"
#include "protocol.h"

Probe room(25), evaporator(26);
struct Sensors {
    Mean t, te;
    void begin() { room.begin(); evaporator.begin(); }
    void request() { room.request(); evaporator.request(); }
    void duringConversion() {}
    void sample() { t.add(room.read()); te.add(evaporator.read()); }
    void finish(Frame &f) {
        char a[16], b[16];
        t.format(a, sizeof a);
        te.format(b, sizeof b);
        snprintf(f.values, sizeof f.values, R"({"T":%s,"Te":%s})", a, b);
    }
};
#if __has_include("secrets.h")
#include "secrets.h"
#else
#include "secrets.example.h"
#endif
#include "node.h"
#endif
