#pragma once
#include "config.h"
#include "history.h"
#include <atomic>
#include <Preferences.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <MQTT.h>
#include <esp_sntp.h>

#define NODE_ID BFT_SITE "/" BFT_FRIDGE "/" BFT_ROLE
#define TOPIC "bft/v1/" NODE_ID
static const char statusTopic[] = TOPIC "/status";
static uint8_t keyBytes[32];
static uint32_t boot, seq;
static std::atomic<bool> synced{false};
static History history;
static SemaphoreHandle_t lockHistory;
static Sensors sensors;
static Window window;

static bool credentials() {
    const char *hex = BFT_KEY_HEX;
    if (strlen(hex) != 64 || !*BFT_SSID || !*BFT_MQTT_PASS || (BFT_TLS && !*BFT_CA_PEM)) return false;
    for (int i = 0; i < 32; ++i) {
        if (!isxdigit(hex[2*i]) || !isxdigit(hex[2*i+1])) return false;
        char pair[] = {hex[2*i], hex[2*i+1], 0};
        keyBytes[i] = strtoul(pair, nullptr, 16);
    }
    return true;
}

static bool sendFrame(MQTTClient &client, const Frame &frame) {
    char body[320], tag[65];
    if (!makeBody(body, sizeof body, NODE_ID, boot, frame) || !signBody(keyBytes, body, tag)) return false;
    String escaped(body);
    escaped.replace("\"", "\\\"");
    String packet = String("{\"body\":\"") + escaped + "\",\"tag\":\"" + tag + "\"}";
    return client.publish(TOPIC "/tele", packet, false, 1);
}

static void network(void *) {
#if BFT_TLS
    WiFiClientSecure transport;
    transport.setCACert(BFT_CA_PEM);
#else
    WiFiClient transport;
#endif
    MQTTClient client(768);
    client.begin(BFT_GATEWAY, BFT_TLS ? 8883 : 1883, transport);
    client.setWill(statusTopic, R"({"online":false})", true, 1);
    int announced = -1;
    for (;;) {
        delay(20);
        if (WiFi.status() != WL_CONNECTED) {
            transport.stop();
            delay(5000);
            if (WiFi.status() != WL_CONNECTED) WiFi.reconnect();
            continue;
        }
        bool ready = synced.load();
        if (BFT_TLS && !ready) continue; // 인증서 유효 기간을 검사할 수 있을 때 접속
        if (!client.connected()) {
            if (!client.connect(BFT_SITE "-" BFT_FRIDGE "-" BFT_ROLE,
                                BFT_FRIDGE "-" BFT_ROLE, BFT_MQTT_PASS)) {
                delay(3000);
                continue;
            }
            announced = -1;
        }
        if (!client.loop()) continue;
        if (announced != ready) {
            char msg[128];
            snprintf(msg, sizeof msg, R"({"online":true,"fw":"0.1.0","ip":"%s","sync":%s,"speed":1})",
                     WiFi.localIP().toString().c_str(), ready ? "true" : "false");
            if (!client.publish(statusTopic, msg, true, 1)) continue;
            announced = ready;
        }
        if (!ready) continue;
        Frame f;
        xSemaphoreTake(lockHistory, portMAX_DELAY);
        bool pending = history.peek(uint64_t(time(nullptr)) * 1000, f);
        xSemaphoreGive(lockHistory);
        if (pending && sendFrame(client, f)) {
            xSemaphoreTake(lockHistory, portMAX_DELAY);
            history.ack(f.seq);
            xSemaphoreGive(lockHistory);
        }
    }
}

static void haltNode(const char *message) {
    Serial.println(message);
    for (;;) delay(1000);
}

void setup() {
    Serial.begin(115200);
    if (!selfTest()) haltNode("HMAC FAIL");
    Serial.println("HMAC OK");
    if (!credentials()) haltNode("secrets.h ?");
    Preferences prefs;
    if (!prefs.begin("bft-" BFT_ROLE, false)) haltNode("NVS FAIL");
    boot = prefs.getUInt("boot", 0) + 1;
    if (!boot || prefs.putUInt("boot", boot) != sizeof boot) haltNode("NVS FAIL");
    prefs.end();
    sensors.begin();
    lockHistory = xSemaphoreCreateMutex();
    WiFi.mode(WIFI_STA);
    WiFi.setAutoReconnect(true);
    WiFi.begin(BFT_SSID, BFT_WIFI_PASS);
    sntp_set_sync_interval(3600000);
    sntp_set_time_sync_notification_cb([](struct timeval *) { synced.store(true); });
    configTime(0, 0, BFT_NTP);
    if (!lockHistory || xTaskCreate(network, "mqtt", 12288, nullptr, 1, nullptr) != pdPASS)
        haltNode("MQTT TASK FAIL");
}

void loop() {
    static bool converting = false;
    static uint32_t requested;
    delay(2);
    if (!synced.load()) return;
    if (converting) {
        if (millis() - requested < Window::conversionMs) return;
        sensors.sample();
        converting = false;
    }
    timeval now;
    gettimeofday(&now, nullptr);
    int64_t sec = now.tv_sec;
    if (sec <= window.last) return;
    // 시각 보정이나 지연으로 빠진 초를 가짜 표본으로 채우지 않는다.
    if (window.ready(sec)) {
        Frame f{uint64_t(window.start) * 1000, seq++, {}};
        sensors.finish(f);
        xSemaphoreTake(lockHistory, portMAX_DELAY);
        history.push(f);
        xSemaphoreGive(lockHistory);
    }
    const uint32_t previous = window.finished + window.dropped;
    if (window.begin(sec, now.tv_usec)) {
        if (sec == window.start) sensors = Sensors{};
        sensors.request();
        requested = millis();
        converting = true;
        sensors.duringConversion();
    }
    const uint32_t total = window.finished + window.dropped;
    if (total != previous && total % 60 == 0)
        Serial.printf("windows=%lu dropped=%lu\n", (unsigned long)total, (unsigned long)window.dropped);
}
