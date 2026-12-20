#include <Arduino.h>
#include <PZEM004Tv30.h>
#define BFT_ROLE "pwr"
#include "protocol.h"

#ifdef BFT_SHT31_ADDR
#include <Wire.h>
#include "sht31.h"
Sht31<TwoWire, BFT_SHT31_ADDR> ambient(Wire);
#else
#include "probe.h"
Probe ambient(25);
#endif

PZEM004Tv30 meter(Serial2, 16, 17);
struct Sensors {
    Mean w, v, i, pf, ta;
    double wh = NAN;
    void begin() { ambient.begin(); }
    void request() { ambient.request(); }
    void sample() { ta.add(ambient.read()); }
    // 외기 온도 변환을 기다리는 동안 Modbus 응답을 받는다.
    void duringConversion() {
        const float voltage = meter.voltage();
        if (!isfinite(voltage)) return;
        v.add(voltage);
        w.add(meter.power());
        i.add(meter.current());
        pf.add(meter.pf());
        const float energy = meter.energy();
        if (isfinite(energy)) wh = round(energy * 1000.0); // 누적 kWh → Wh
    }
    void finish(Frame &f) {
        char a[16], b[16], c[16], d[16], e[16], g[16];
        w.format(a, sizeof a, 1);
        v.format(b, sizeof b, 1);
        i.format(c, sizeof c, 3);
        pf.format(d, sizeof d);
        Mean total;
        total.add(wh);
        total.format(e, sizeof e, 1);
        ta.format(g, sizeof g);
        snprintf(f.values, sizeof f.values,
                 R"({"W":%s,"V":%s,"I":%s,"PF":%s,"Wh":%s,"Ta":%s})", a,b,c,d,e,g);
    }
};
#if __has_include("secrets.h")
#include "secrets.h"
#else
#include "secrets.example.h"
#endif
#include "node.h"
