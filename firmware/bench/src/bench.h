#pragma once
#include <stdint.h>
#include <stdio.h>
#include <array>

namespace bench {
enum Mode { Plain, Hmac, Tls, Both };
using Order = std::array<Mode, 4>;

inline Order shuffleModes(uint32_t seed, unsigned round) {
    Order modes{{Plain, Hmac, Tls, Both}};
    uint32_t x = seed + 0x9e3779b9u * round;
    for (unsigned i = 3; i; --i) {
        x ^= x << 13;
        x ^= x >> 17;
        x ^= x << 5;
        unsigned j = x % (i + 1);
        Mode tmp = modes[i];
        modes[i] = modes[j];
        modes[j] = tmp;
    }
    return modes;
}

struct Sample { unsigned bytes, encode, sign, ack; };
struct Phase { unsigned start, end, messages; };
struct Counts { unsigned connections, messages, phases, failures; };
struct Row {
    unsigned trial, order;
    Mode mode;
    const char *name() const {
        const char *names[] = {"plain", "hmac", "tls", "hmac_tls"};
        return names[mode];
    }
};

struct Line { char value[192]; };
template<typename... Args>
inline Line format(const char *pattern, Args... args) {
    Line line;
    snprintf(line.value, sizeof line.value, pattern, args...);
    return line;
}
inline Line meta(const char *fw, unsigned cpu, const char *sdk, unsigned seed, int rssi) {
    return format("BENCH,meta,1,%s,%u,%s,%u,%d", fw, cpu, sdk, seed, rssi);
}
inline Line conn(Row r, const char *kind, unsigned us, unsigned heap, unsigned low) {
    return format("BENCH,conn,%s,%u,%u,%s,%u,%u,%u", kind, r.trial, r.order, r.name(), us, heap, low);
}
inline Line msg(Row r, unsigned n, Sample s) {
    return format("BENCH,msg,%u,%u,%s,%u,%u,%u,%u,%u", r.trial, r.order, r.name(),
                  n, s.bytes, s.encode, s.sign, s.ack);
}
inline Line phase(Row r, const char *kind, Phase p) {
    return format("BENCH,phase,%u,%u,%s,%s,%u,%u,%u", r.trial, r.order, r.name(),
                  kind, p.start, p.end, p.messages);
}
inline Line fail(Row r, const char *kind, const char *why) {
    return format("BENCH,fail,%s,%u,%u,%s,%s", kind, r.trial, r.order, r.name(), why);
}
inline Line done(Counts c) {
    return format("BENCH,done,%u,%u,%u,%u", c.connections, c.messages, c.phases, c.failures);
}
}
