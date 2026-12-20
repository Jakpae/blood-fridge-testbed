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
    bool begin(int64_t sec) {
        if (sec <= last) return false;
        if (last + 1 != sec) start = -1;
        last = sec;
        if (sec % 10 == 0) start = sec;
        return start >= 0;
    }
    bool complete() const { return start >= 0 && last == start + 9; }
};
