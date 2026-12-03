#include <Arduino.h>
#include <WiFi.h>
#include <WiFiMulti.h>
#include <ESPAsyncWebServer.h>
#include <ElegantOTAPro.h>
#include "secrets.h"
#include "traffic/Esp32JournalPartition.h"

namespace {
constexpr size_t journalBytes = 1024U * 1024U;
WiFiMulti networks;
AsyncWebServer server(80);
traffic::Esp32JournalPartition partition;
bool approvedLayout = false;

// The production partition guard checks label, subtype, encryption, OTA bounds
// and size. Use only the guarded read operation. JournalStore::open can write.
void sendJournal(AsyncWebServerRequest* request) {
    if (!approvedLayout) {
        request->send(503, "text/plain", "Gate journal partition layout rejected");
        return;
    }
    auto* response = request->beginResponse("application/octet-stream", journalBytes,
        [](uint8_t* buffer, size_t available, size_t index) -> size_t {
            if (index >= journalBytes) return 0;
            const size_t remaining = journalBytes - index;
            const size_t length = available < remaining ? available : remaining;
            return partition.read(index, buffer, length) ? length : 0;
        });
    response->addHeader("Cache-Control", "no-store");
    request->send(response);
}
}

void setup() {
    // Keep Wi-Fi connection settings in RAM. Do not initialize SD, counts,
    // the journal store, MQTT, RTC, calendar or production session services.
    approvedLayout = partition.begin();
    WiFi.persistent(false);
    WiFi.setHostname("espGateCounter");
    WiFi.mode(WIFI_STA);
    networks.addAP(secret_ssid_AP_1, secret_pass_AP_1);
    networks.addAP(secret_ssid_AP_2, secret_pass_AP_2);
    networks.addAP(secret_ssid_AP_3, secret_pass_AP_3);
    networks.addAP(secret_ssid_AP_4, secret_pass_AP_4);
    networks.addAP(secret_ssid_AP_5, secret_pass_AP_5);
#if defined(secret_ssid_AP_6) && defined(secret_pass_AP_6)
    networks.addAP(secret_ssid_AP_6, secret_pass_AP_6);
#elif defined(secret_ssid_AP_6) || defined(secret_pass_AP_6)
#error "AP 6 requires both secret_ssid_AP_6 and secret_pass_AP_6"
#endif
    server.on("/identity", HTTP_GET, [](AsyncWebServerRequest* request) {
        request->send(200, "text/plain", "espGateCounter-journal-readback-1");
    });
    server.on("/gate-journal.bin", HTTP_GET, sendJournal);
    // Keep the existing firmware-only return path available, even on layout failure.
    ElegantOTA.setFilesystemMode(false);
    ElegantOTA.setAutoReboot(true);
    ElegantOTA.setID("espGateCounter");
    ElegantOTA.setFWVersion("gate-readback-1");
    ElegantOTA.begin(&server);
    server.begin();
}

void loop() {
    if (WiFi.status() != WL_CONNECTED) networks.run();
    ElegantOTA.loop();
    delay(10);
}
