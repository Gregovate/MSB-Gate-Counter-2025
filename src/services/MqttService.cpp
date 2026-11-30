#include "traffic/Firmware.h"
#include "traffic/DatedOccupancy.h"
#include "traffic/MagneticDiagnostics.h"


namespace { traffic::EntranceReading lastEntrance, liveEntrance; }
String occupancyText() {
    if(!productionActive())return String(carCounterCars-totalDailyCars);
    const bool official = officialOccupancyNow();
    const auto& entrance = official ? lastEntrance : liveEntrance;
    int balance;
    const int exits = official ? officialDailyPassages() : totalDailyCars;
    if (!entrance.balance(officialCountDate(), exits, balance)) return "unknown";
    return String(balance);
}

void publishMQTT(const char *topic, const String &message, bool retainFlag) {
    if (!countTopicPublishable(topic) || !mqttOnline()) return;
    mqtt_client.publish(topic,message.c_str(),retainFlag);
    // HA can reconstruct the balance even if Gate missed the matching entry message.
    // The delayed Gate reset must finish before official exits can be used as a baseline.
    if (strcmp(topic, MQTT_PUB_EXIT_CARS) == 0 && productionActive() &&
        flagDailyShowStartReset && officialCountsComplete && officialCountDate()) {
        traffic::EntranceReading exits;
        exits.date = officialCountDate();
        exits.passages = officialDailyPassages();
        exits.stamp = rtc.now().unixtime();
        char payload[48];
        exits.encode(payload);
        mqtt_client.publish("msb/traffic/GateCounter/Cars/officialExitsDated", payload, true);
    }
    start_MqttMillis=millis();
}

void publishMQTT(const char *topic, const String &message) {
    publishMQTT(topic, message, false);
}







void KeepMqttAlive() {
    publishMagneticDiagnostics();
    inParkCars=carCounterCars-totalDailyCars;
    publishTimingConfig();
    publishOperatingSettings();
    publishMQTT(MQTT_PUB_ALARM, gateStuckAlarmActive ? "ALARM_GATE_STUCK" : "CLEAR", true);
    publishHourlySnapshot();
    publishCountHealth();
    publishRecordingCalendar();

    // ---- Heartbeat (retained, ONLY here) ----
    publishMQTT(MQTT_PUB_FIRMWARE, String(FWVersion), true);

    publishMQTT(
        MQTT_PUB_HEARTBEAT,
        String("{\"boot\":\"") + bootTimestamp +
        "\",\"now\":\"" + getRtcTimestamp() +
        "\",\"exit\":" + totalDailyCars +
        ",\"entranceStamp\":" + String((officialOccupancyNow() ? lastEntrance : liveEntrance).stamp) +
        ",\"inpark\":" + (occupancyText()=="unknown" ? String("null") : occupancyText()) +
        ",\"rssi\":" + WiFi.RSSI() +
        "}",
        true
    );

    // Shared environment service owns periodic publication and validity.

    // ---- Retained core counts ----
    publishMQTT(MQTT_PUB_EXIT_CARS,   String(totalDailyCars), true);
    publishMQTT(MQTT_PUB_INPARK_CARS, occupancyText(),     true);
    publishMQTT(MQTT_PUB_SHOWTOTAL,   String(totalShowCars),  true);  // if you want it retained too

    // ---- WiFi diagnostics (retained, NEW TREE topics) ----
    publishMQTT(MQTT_PUB_WIFI_RSSI, String(WiFi.RSSI()), true);
    publishMQTT(MQTT_PUB_WIFI_SSID, WiFi.SSID(),        true);
    publishMQTT(MQTT_PUB_WIFI_IP,   WiFi.localIP().toString(), true);

    // DO NOT touch start_MqttMillis here anymore
}

void publishHello(const char* status, const char* msg, bool retainFlag) {
  char buf[256];

  snprintf(buf, sizeof(buf),
      "{"
        "\"device\":\"%s\","
        "\"status\":\"%s\","
        "\"fw\":\"%s\","
        "\"boot\":\"%s\","
        "\"msg\":\"%s\""
      "}",
      THIS_MQTT_CLIENT,
      status,
      FWVersion,
      bootTimestamp.c_str(),
      msg
  );

  publishMQTT(MQTT_PUB_HELLO, String(buf), retainFlag);
}

void debugInPark(const char* reason) {
    String msg = String(reason) +
                 " Enter=" + String(carCounterCars) +
                 " Exit="  + String(totalDailyCars) +
                 " InPark=" + occupancyText();
    publishMQTT(MQTT_DEBUG_LOG, msg);
}

bool topicIs(const char* t, const char* target) {
  return strcmp(t, target) == 0;
}

void publishStateExitInPark() {
  publishMQTT(MQTT_PUB_EXIT_CARS,   String(totalDailyCars), true);
  publishMQTT(MQTT_PUB_INPARK_CARS, occupancyText(),     true);
}

void publishTimingConfig() {
    // Commands remain HA-owned; expose the actual applied values separately.
    publishConfigState(MQTT_SUB_GATE_TIMEOUT, String(gateCounterTimeout));
    publishConfigState(MQTT_SUB_CARMS, String(carDetectMS));
}

bool parseCountCorrection(const char* p,uint32_t& value) {
    if (!*p) return false;
    uint32_t n=0;
    while (*p) {
        if (*p<'0' || *p>'9' || n>(2147483647UL-(*p-'0'))/10) return false;
        n=n*10+(*p++-'0');
    }
    value=n;return true;
}

void callback(char* topic, byte* payload, unsigned int length) {
    // Bound stack use and reject embedded NULs/truncated command payloads.
    if (length>180) return;
    char message[181];memcpy(message,payload,length);message[length]='\0';
    if (strlen(message)!=length) return;
    if (handleOperatingCommand(topic,message)) return;
    String command(topic);
    if(command==String(topic_base_path)+"/Config/resetDaysRunning") {
        if(acceptDaysRunning(message))flagDailyShowSummarySaved=false;
        return;
    }
    if (command==MQTT_SUB_CC_SHOW_START_DATE || command==String(topic_base_path)+"/Config/showStartDate") {
        acceptShowStartDate(String(message));return;
    }
    if(command=="msb/traffic/CarCounter/Calendar/daysRunningAnchor") {
        unsigned long season=0,anchor=0;char extra=0;
        if(sscanf(message,"%lu,%lu%c",&season,&anchor,&extra)==2 &&
           applyDaysAnchor(season,anchor))flagDailyShowSummarySaved=false;
        return;
    }
    if(command==traffic::datedEntryTopic || command==traffic::liveEntryTopic) {
        auto& entrance = command==traffic::datedEntryTopic ? lastEntrance : liveEntrance;
        if(entrance.accept(message,officialCountDate(),rtc.now().unixtime()))publishStateExitInPark();
        return;
    }
    if (topicIs(topic,MQTT_SUB_CC_ENTER_TOTAL)) {
        if(productionActive())return;
        uint32_t count=0;if (!parseCountCorrection(message,count)) return;
        carCounterCars=count;inParkCars=carCounterCars-totalDailyCars;
        publishStateExitInPark();return;
    }
    if (topicIs(topic,MQTT_SUB_LOGGING)) {
        if (strcmp(message,"1")==0) loggingEnabled=true;
        else if (strcmp(message,"0")==0) loggingEnabled=false;
        return;
    }
    // Old retained resets, calendar mirrors and individual timing commands
    // are deliberately inert. RTC owns the date; HA owns the full settings transaction.
}

void applyOperatingDetector(int alarmMs,int detectMs) {
    gateCounterTimeout=alarmMs;carDetectMS=detectMs;
}
