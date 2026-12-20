#pragma once
#include "protocol.h"

// 호출자가 동시 접근을 직렬화한다. 전송 중 넘쳐도 다른 항목을 지우지 않는다.
class History {
    static constexpr unsigned capacity = 360;
    Frame items[capacity];
    unsigned head = 0, used = 0;
    void drop() {
        head = (head + 1) % capacity;
        --used;
    }
public:
    void push(const Frame &f) {
        if (used == capacity) drop();
        items[(head + used++) % capacity] = f;
    }
    bool peek(uint64_t now, Frame &f) {
        while (used && items[head].ts + 3600000ULL < now) drop();
        if (used) f = items[head];
        return used != 0;
    }
    void ack(uint32_t seq) {
        if (used && items[head].seq == seq) drop();
    }
};

struct Window {
    int64_t start = -1;
    int64_t last = -1;
    static constexpr uint32_t conversionMs = 750;
    static constexpr uint32_t latestUs = (1000 - conversionMs) * 1000;
    uint32_t finished = 0, dropped = 0;

    bool complete() const { return start >= 0 && last == start + 9; }
    bool ready(int64_t sec) const { return complete() && sec == last + 1; }

    bool begin(int64_t sec, uint32_t usec = 0) {
        if (sec <= last) return false;
        if (ready(sec)) ++finished;
        else if (start >= 0 && last + 1 != sec) ++dropped;
        if (last + 1 != sec) start = -1;
        last = sec;
        if (sec % 10 == 0) start = sec;
        // 한 초 안에 변환 대기 시간을 확보하지 못하면 해당 구간만 한 번 센다.
        if (start >= 0 && usec > latestUs) {
            ++dropped;
            start = -1;
        }
        return start >= 0;
    }
};
