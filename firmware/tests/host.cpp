#include <cassert>
#include "history.h"

int main() {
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
    puts("HMAC OK, UTC OK, FIFO OK");
}
