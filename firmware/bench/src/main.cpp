#include <Arduino.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <MQTT.h>
#include <esp_sntp.h>
#include <esp_timer.h>
#include <atomic>
#include "protocol.h"
#include "bench.h"
#if __has_include("secrets.h")
#include "secrets.h"
#else
#include "secrets.example.h"
#endif

using namespace bench;
static Sample samples[SAMPLE_COUNT];
static Counts counts{};
static uint8_t key[32];
static std::atomic<bool> synced{false};
static constexpr int marker = 4;
static constexpr int timeoutMs = 10000;

static const char *sendOne(MQTTClient &client, bool sign, unsigned seq, Sample &s) {
    timeval now;
    gettimeofday(&now, nullptr);
    Frame f{uint64_t(now.tv_sec) * 1000 + now.tv_usec / 1000, seq, R"({"T":4.12,"Te":-8.4})"};
    char body[320], tag[65];
    String packet;
    const char *payload = body;
    s.sign = 0;
    int64_t start = esp_timer_get_time();
    if (!makeBody(body, sizeof body, "lab01/fr01/env", 7, f)) return "body";
    if (sign) {
        int64_t before = esp_timer_get_time();
        if (!signBody(key, body, tag)) return "sign";
        s.sign = esp_timer_get_time() - before;
        String escaped(body);
        escaped.replace("\"", "\\\"");
        packet = String("{\"body\":\"") + escaped + "\",\"tag\":\"" + tag + "\"}";
        payload = packet.c_str();
        if (!packet.length() || !escaped.length()) return "envelope";
    }
    s.encode = esp_timer_get_time() - start - s.sign;
    s.bytes = strlen(payload);
    start = esp_timer_get_time();
    bool ok = client.publish("bench/v1/esp32", payload, false, 1);
    s.ack = esp_timer_get_time() - start;
    return ok && s.ack <= timeoutMs * 1000 ? nullptr : "puback";
}

static const char *measurePhase(MQTTClient &client, bool sign, bool paced, Phase &p) {
    const unsigned duration = paced ? PACED_MS : IDLE_MS;
    const char *error = nullptr;
    if (paced) digitalWrite(marker, HIGH);
    p.start = millis();
    unsigned last = p.start - PERIOD_MS;
    while (millis() - p.start < duration) {
        if (!client.loop()) {
            error = "loop";
            break;
        }
        if (paced && millis() - last >= PERIOD_MS) {
            last = millis();
            Sample unused;
            error = sendOne(client, sign, 1000 + p.messages, unused);
            if (error) break;
            ++p.messages;
        } else delay(1);
    }
    p.end = millis();
    digitalWrite(marker, LOW);
    return error;
}

enum Run { Persistent, Reconnect, Power };
static void measure(Run run, Row row) {
    const char *kinds[] = {"persistent", "reconnect", "power"};
    const char *kind = kinds[run];
    bool tls = row.mode == Tls || row.mode == Both;
    bool sign = row.mode == Hmac || row.mode == Both;
    WiFiClient plain;
    WiFiClientSecure secure;
    secure.setCACert(BENCH_CA);
    secure.setHandshakeTimeout(5);
    WiFiClient &net = tls ? static_cast<WiFiClient &>(secure) : plain;
    MQTTClient client(768);
    int port = tls ? 8883 : 1883;
    client.begin(BENCH_HOST, port, net);
    Serial.flush();
    // TCP와 TLS에 쓴 시간을 빼고 남은 시간만 CONNACK을 기다린다.
    int64_t start = esp_timer_get_time();
    bool connected = tls ? secure.connect(BENCH_HOST, port, 5000)
                         : plain.connect(BENCH_HOST, port, timeoutMs);
    int remaining = timeoutMs - int((esp_timer_get_time() - start + 999) / 1000);
    if (connected && remaining > 0) {
        client.setTimeout(remaining);
        connected = client.connect("bench", "bench", BENCH_PASSWORD, true);
    } else connected = false;
    unsigned elapsed = esp_timer_get_time() - start;
    connected = connected && elapsed <= timeoutMs * 1000;
    unsigned heap = ESP.getFreeHeap(), low = ESP.getMinFreeHeap();
    client.setTimeout(timeoutMs);
    const char *error = connected ? nullptr : "connect";
    unsigned n = 0, phases = 0;
    Phase records[2]{};
    if (connected && run == Persistent) {
        Sample discard;
        for (unsigned i = 0; i < WARMUP_COUNT + SAMPLE_COUNT; ++i) {
            error = sendOne(client, sign, 1000 + i, i < WARMUP_COUNT ? discard : samples[n]);
            if (error) break;
            if (i >= WARMUP_COUNT) ++n;
        }
    } else if (connected && run == Power) {
        while (!error && phases < 2) {
            error = measurePhase(client, sign, phases == 1, records[phases]);
            ++phases;
        }
    }
    if (!error) client.disconnect();
    net.stop();

    if (connected && run != Power) {
        Serial.println(conn(row, kind, elapsed, heap, low).value);
        ++counts.connections;
    }
    for (unsigned i = 0; i < n; ++i)
        Serial.println(msg(row, i + 1, samples[i]).value);
    counts.messages += n;
    for (unsigned i = 0; i < phases; ++i)
        Serial.println(phase(row, i ? "paced" : "idle", records[i]).value);
    counts.phases += phases;
    if (error) {
        Serial.println(fail(row, kind, error).value);
        ++counts.failures;
    }
}

static void haltBench(const char *reason) {
    Serial.println(reason);
    for (;;) delay(1000);
}

void setup() {
    pinMode(marker, OUTPUT);
    digitalWrite(marker, LOW);
    Serial.begin(115200);
    // 예시 설정으로 빌드해도 측정 코드까지 링크해 용량을 확인한다.
    volatile bool configured = *BENCH_SSID && *BENCH_PASSWORD && *BENCH_CA;
    if (!configured) haltBench("secrets.h missing");
    WiFi.mode(WIFI_STA);
    WiFi.begin(BENCH_SSID, BENCH_WIFI_PASS);
    unsigned start = millis();
    while (WiFi.status() != WL_CONNECTED) {
        if (millis() - start >= 30000) haltBench("Wi-Fi timeout");
        delay(50);
    }
    sntp_set_time_sync_notification_cb([](timeval *) { synced.store(true); });
    configTime(0, 0, BENCH_NTP);
    start = millis();
    while (!synced.load()) {
        if (millis() - start >= 30000) haltBench("SNTP timeout");
        delay(50);
    }
    if (!selfTest()) haltBench("HMAC selfTest failed");
    for (unsigned i = 0; i < sizeof key; i += 4) {
        uint32_t word = esp_random();
        memcpy(key + i, &word, sizeof word);
    }
    Serial.println(meta("bench-1", ESP.getCpuFreqMHz(), ESP.getSdkVersion(), BENCH_SEED, WiFi.RSSI()).value);
    unsigned round = 0;
    const unsigned trials[] = {PERSIST_TRIALS, RECONNECT_TRIALS, 1};
    for (Run run : {Persistent, Reconnect, Power}) {
        for (unsigned t = 1; t <= trials[run]; ++t) {
            Order modes = shuffleModes(BENCH_SEED, ++round);
            for (unsigned i = 0; i < modes.size(); ++i)
                measure(run, Row{t, i + 1, modes[i]});
        }
    }
    Serial.println(done(counts).value);
}

void loop() { delay(1000); }
