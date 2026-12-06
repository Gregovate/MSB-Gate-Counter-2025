#include "traffic/Firmware.h"
#include "traffic/CounterMqttSession.h"

void displayMqttStatus(bool connected) {
    display.setTextSize(1);
    display.setTextColor(WHITE);
    display.setCursor(0, connected ? line5 : line6);
    display.println(connected ? "MQTT Connect" : "MQTT Error");
    display.display();
}

bool prepareCounterMqttSession() {
    return mqtt_client.subscribe(MQTT_SUB_CC_ENTER_TOTAL);
}

void publishCounterReconnectSnapshot() {
    lastBeamAState=lastBeamBState=-1; // Republish both physical levels.
    publishFirmwareVersion();
    publishMQTT(MQTT_PUB_SEASON_YEAR,   String(determineSeasonYear(rtc.now())), true);
    publishMQTT(MQTT_PUB_SEASON_FOLDER, seasonFolder, true);

    publishEnvironmentState();

    // retained core counts
    publishMQTT(MQTT_PUB_EXIT_CARS,   String(totalDailyCars), true);
    publishMQTT(MQTT_PUB_INPARK_CARS, occupancyText(),     true);

    publishReconnectNetworkDiagnostics();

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

    subscribeCounterSettings();
    KeepMqttAlive();

    // Log subscriptions
    Serial.println("Subscribed to MQTT topics.");
    publishMQTT(MQTT_DEBUG_LOG, "MQTT connected and topics subscribed.");
}
