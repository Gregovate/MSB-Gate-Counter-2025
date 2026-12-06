#include "traffic/Firmware.h"
#include "secrets.h"
#include "traffic/GateMqttStatus.h"
#include <atomic>

// Extracted from the production baseline; behavior fixes are separate changes.
// Register the same five configured APs at the original setup position.
void configureWifiAccessPoints() {
    wifiMulti.addAP(secret_ssid_AP_1, secret_pass_AP_1);
    wifiMulti.addAP(secret_ssid_AP_2, secret_pass_AP_2);
    wifiMulti.addAP(secret_ssid_AP_3, secret_pass_AP_3);
    wifiMulti.addAP(secret_ssid_AP_4, secret_pass_AP_4);
    wifiMulti.addAP(secret_ssid_AP_5, secret_pass_AP_5);
}

void configureAdditionalWifiAccessPoints() {
    // The sixth entry is private, like the original five. A missing half-pair
    // is a compile error rather than silently disabling the requested AP.
#if defined(secret_ssid_AP_6) && defined(secret_pass_AP_6)
    wifiMulti.addAP(secret_ssid_AP_6,secret_pass_AP_6);
#elif defined(secret_ssid_AP_6) || defined(secret_pass_AP_6)
#error "AP 6 requires both secret_ssid_AP_6 and secret_pass_AP_6"
#endif
}

void setup_wifi() {
    static unsigned long lastAttempt=0;
    static unsigned int ap=0;
    static bool started=false;
    if (WiFi.status()==WL_CONNECTED) return;
    if (started && millis()-lastAttempt<15000UL) return;
    started=true;lastAttempt=millis();
    const char* ssids[]={secret_ssid_AP_1,secret_ssid_AP_2,secret_ssid_AP_3,secret_ssid_AP_4,secret_ssid_AP_5
#if defined(secret_ssid_AP_6) && defined(secret_pass_AP_6)
        ,secret_ssid_AP_6
#endif
    };
    const char* passwords[]={secret_pass_AP_1,secret_pass_AP_2,secret_pass_AP_3,secret_pass_AP_4,secret_pass_AP_5
#if defined(secret_ssid_AP_6) && defined(secret_pass_AP_6)
        ,secret_pass_AP_6
#endif
    };
    WiFi.begin(ssids[ap],passwords[ap]);
    ap=(ap+1)%(sizeof(ssids)/sizeof(ssids[0]));
}

namespace {
// Only the main loop selects brokers. HTTP reads cached diagnostics without
// touching PubSubClient while the handshake task owns its socket.
enum class ReportingPhase { Starting, WaitingForWifi, Connecting, Connected, RetryWait };
std::atomic<ReportingPhase> reportingPhase{ReportingPhase::Starting};

void setReportingPhase(ReportingPhase phase) {
    if (reportingPhase.load(std::memory_order_relaxed) != phase)
        reportingPhase.store(phase, std::memory_order_relaxed);
}
std::atomic<int> attemptedSlot{0}; // One-based, zero until the first attempt.
std::atomic<unsigned long> connectAttempts{0};
std::atomic<unsigned long> failedAttempts{0};
}

GateMqttStatus gateMqttStatus() {
    static const char* const labels[] = {"STARTING", "WAITING_FOR_WIFI", "CONNECTING", "CONNECTED", "RETRY_WAIT"};
    return {labels[static_cast<unsigned>(reportingPhase.load())], attemptedSlot.load(),
            connectAttempts.load(), failedAttempts.load()};
}

static void publishGateReconnectSnapshot(int brokerIndex) {
    lastBeamAState=lastBeamBState=-1; // Republish both physical levels on the next drain.
    Serial.printf("Connected to MQTT server: %s\n", mqtt_configs[brokerIndex].server);

    // Display connection status
    display.setTextSize(1);
    display.setTextColor(WHITE);
    display.setCursor(0,line5);
    display.println("MQTT Connect");
    display.display();
    Serial.println("connected!");
    Serial.println("Waiting for Car");

    // Once connected, publish an announcement (retained)
    publishHello("online", "Gate Counter ONLINE", true);
    publishMQTT(MQTT_PUB_FIRMWARE, FWVersion, true);
    publishMQTT(MQTT_PUB_SEASON_YEAR,   String(determineSeasonYear(rtc.now())), true);
    publishMQTT(MQTT_PUB_SEASON_FOLDER, seasonFolder, true);


    publishEnvironmentState(); // Same validity-aware reconnect state on both devices.

    // retained core counts
    publishMQTT(MQTT_PUB_EXIT_CARS,   String(totalDailyCars), true);
    publishMQTT(MQTT_PUB_INPARK_CARS, occupancyText(),     true);

    // ===== WiFi telemetry (retained) =====
    publishMQTT(MQTT_PUB_WIFI_SSID, WiFi.SSID(), true);
    publishMQTT(MQTT_PUB_WIFI_RSSI, String(WiFi.RSSI()), true);
    publishMQTT(MQTT_PUB_WIFI_IP,   WiFi.localIP().toString(), true);

    // GAL 25-11-22: retained online snapshot for remote debugging
    publishDebugEvent(
        "online",
        "ssid=" + WiFi.SSID() +
        " rssi=" + String(WiFi.RSSI()) +
        " ip=" + WiFi.localIP().toString(),
        true
    );

    // Subscribe to necessary topics (NEW TREE)
    mqtt_client.subscribe(MQTT_SUB_CC_SHOW_TOTAL);
    mqtt_client.subscribe(MQTT_SUB_GATE_RESET_DAILY);
    mqtt_client.subscribe(MQTT_SUB_GATE_RESET_SHOW);
    mqtt_client.subscribe(MQTT_SUB_GATE_RESET_DOM);
    if(mqtt_client.publish(MQTT_SUB_GATE_RESET_DAYS,"",true))mqtt_client.subscribe(MQTT_SUB_GATE_RESET_DAYS);
    mqtt_client.subscribe(MQTT_SUB_GATE_TIMEOUT);
    mqtt_client.subscribe(MQTT_SUB_CARMS);
    mqtt_client.subscribe(MQTT_SUB_LOGGING);
    mqtt_client.subscribe(MQTT_SUB_CC_SHOW_START_DATE);
    mqtt_client.subscribe(MQTT_SUB_CC_DAY_OF_MONTH);
    mqtt_client.subscribe(MQTT_SUB_CC_DAYS_RUNNING);
    mqtt_client.subscribe("msb/traffic/CarCounter/Calendar/daysRunningAnchor");


    mqtt_client.subscribe((String(topic_base_path)+"/Config/operatingSettings").c_str());
    mqtt_client.subscribe((String(topic_base_path)+"/Config/countCorrection").c_str());
    mqtt_client.subscribe((String(topic_base_path)+"/Config/ackStorageRecovery").c_str());
    mqtt_client.subscribe((String(topic_base_path)+"/Config/showStartDate").c_str());
    KeepMqttAlive();

    // Log subscriptions
    Serial.println("Subscribed to MQTT topics.");
    publishMQTT(MQTT_DEBUG_LOG, "MQTT connected and topics subscribed.");
}

void MQTTreconnect() {
    static int brokerIndex = 0;
    static bool waitingForResult = false;
    static unsigned long lastAttempt = 0;
    constexpr unsigned long retryIntervalMs = 5000;
    if (WiFi.status() != WL_CONNECTED || mqtt_servers_count <= 0) return;
    if (mqttConnectionBusy()) {
        setReportingPhase(ReportingPhase::Connecting);
        return;
    }

    const auto& broker = mqtt_configs[brokerIndex];
    if (waitingForResult) {
        // Consume the result for the same broker that started this handshake.
        // Even an immediately completed worker is consumed on a later pass.
        waitingForResult = false;
        if (pollMqttConnection(broker.username, broker.password)) {
            if (mqtt_client.subscribe(MQTT_SUB_CC_ENTER_TOTAL)) {
                setReportingPhase(ReportingPhase::Connected);
                publishGateReconnectSnapshot(brokerIndex);
                brokerIndex = 0; // A later disconnect starts again at the preferred broker.
                return;
            }
            Serial.println("MQTT entrance subscription failed");
            mqtt_client.disconnect();
        } else {
            Serial.printf("MQTT connection failed for %s (rc=%d)\n", broker.server, mqtt_client.state());
        }
        ++failedAttempts;
        setReportingPhase(ReportingPhase::RetryWait);
        brokerIndex = (brokerIndex + 1) % mqtt_servers_count;
        if (brokerIndex == 0) {
            display.setTextSize(1);
            display.setTextColor(WHITE);
            display.setCursor(0, line6);
            display.println("MQTT Error");
            display.display();
        }
        return;
    }

    if (mqttOnline()) return;
    if (millis() - lastAttempt < retryIntervalMs) {
        setReportingPhase(ReportingPhase::RetryWait);
        return;
    }
    lastAttempt = millis();
    attemptedSlot.store(brokerIndex + 1);
    ++connectAttempts;
    setReportingPhase(ReportingPhase::Connecting);
    if (mqtt_client.getBufferSize() < 768) mqtt_client.setBufferSize(768);
    mqtt_client.setSocketTimeout(1);
    mqtt_client.setServer(broker.server, broker.port);
    mqtt_client.setCallback(callback);
    Serial.printf("Trying MQTT server: %s:%d\n", broker.server, broker.port);
    waitingForResult = true;
    pollMqttConnection(broker.username, broker.password);
}

void checkWiFiConnection() {
    if (WiFi.status() != WL_CONNECTED) {
        setReportingPhase(ReportingPhase::WaitingForWifi);
        setup_wifi();
        return;
    }
    if (!mqttOnline()) {
        MQTTreconnect();
        return;
    }
    setReportingPhase(ReportingPhase::Connected);
    serviceConnectedBroker();
}

void serviceConnectedBroker() {
    espGateCounter.setReceiveLimit(mqtt_client.getBufferSize());
    mqtt_client.loop();
}
