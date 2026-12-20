#pragma once
#include <stdint.h>
#include <stdio.h>
#include <math.h>
#include <string.h>
#include <mbedtls/md.h>

struct Mean {
    double sum = 0;
    unsigned count = 0;
    void add(double value) {
        if (isfinite(value)) {
            sum += value;
            ++count;
        }
    }
    void format(char *out, size_t size, unsigned digits = 2) const {
        if (!count) {
            snprintf(out, size, "null");
            return;
        }
        snprintf(out, size, "%.*f", int(digits), sum / count);
        // 소수부의 불필요한 0을 지우고 최소 한 자리는 남긴다.
        size_t n = strlen(out);
        while (n > 2 && out[n-1] == '0' && out[n-2] != '.') out[--n] = 0;
    }
};

struct Frame {
    uint64_t ts;
    uint32_t seq;
    char values[144];
};

inline bool makeBody(char *buf, size_t size, const char *id, uint32_t boot, const Frame &f) {
    int n = snprintf(buf, size, "{\"id\":\"%s\",\"boot\":%lu,\"seq\":%lu,\"ts\":%llu,\"v\":%s}",
                     id, (unsigned long)boot, (unsigned long)f.seq, (unsigned long long)f.ts, f.values);
    return n > 0 && size_t(n) < size;
}

inline bool signBody(const uint8_t *key, const char *body, char tag[65]) {
    uint8_t digest[32];
    auto md = mbedtls_md_info_from_type(MBEDTLS_MD_SHA256);
    if (!md || mbedtls_md_hmac(md, key, 32, (const uint8_t *)body, strlen(body), digest)) return false;
    for (int i = 0; i < 32; ++i) snprintf(tag + 2*i, 3, "%02x", digest[i]);
    return true;
}

inline bool selfTest() {
    uint8_t key[32];
    for (int i = 0; i < 32; ++i) key[i] = i;
    // emulator/tests/test_envelope.py의 공개 시험 벡터
    Frame f{1766200000123ULL, 1532, R"({"T":4.12,"Te":-8.4})"};
    char body[256], tag[65];
    return makeBody(body, sizeof body, "lab01/fr01/env", 7, f) && signBody(key, body, tag) &&
        !strcmp(tag, "0d32ff43389e343c64bcf6a49ae9dc7104fa3deb7ee732063d3210925cdb1a23");
}
