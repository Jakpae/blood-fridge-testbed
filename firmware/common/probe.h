#pragma once
#include <OneWire.h>
#include <DallasTemperature.h>

class Probe {
    OneWire bus;
    DallasTemperature ds;
public:
    explicit Probe(int pin): bus(pin), ds(&bus) {}
    void begin() {
        ds.begin();
        ds.setWaitForConversion(false);
    }
    void request() { ds.requestTemperatures(); }
    float read() {
        float t = ds.getTempCByIndex(0);
        return t == DEVICE_DISCONNECTED_C ? NAN : t;
    }
};
