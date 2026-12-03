#include "traffic/Firmware.h"
#include "traffic/MagneticDiagnostics.h"


namespace {
uint32_t entranceDay = 0;
uint32_t entranceStamp = 0;
}

String occupancyText() {
    if (!entranceDay || entranceDay != officialCountDate()) return "unknown";
    return String(carCounterCars - totalDailyCars);
}

namespace {
bool dailyPending = false, occupancyPending = false, showPending = false;
unsigned long lastLiveRetry = 0;
}

void publishMQTT(const char *topic, const String &message, bool retainFlag) {
    if (!countTopicPublishable(topic)) return;
    const bool online = mqttOnline();
    const bool sent = online && mqtt_client.publish(topic, message.c_str(), retainFlag);
    if (online) start_MqttMillis = millis();
    if (!retainFlag) return;

    // These topics are absolute state. A reset or newer passage supersedes
    // any failed value, so retry from the current counts rather than a FIFO.
    if (strcmp(topic, MQTT_PUB_EXIT_CARS) == 0) dailyPending = !sent;
    if (strcmp(topic, MQTT_PUB_INPARK_CARS) == 0) occupancyPending = !sent;
    if (strcmp(topic, MQTT_PUB_SHOWTOTAL) == 0) showPending = !sent;
}

void retryLiveCountPublish() {
    if (!(dailyPending || occupancyPending || showPending)) return;
    const unsigned long now = millis();
    if (now - lastLiveRetry < 250UL || !mqttOnline() || !countsReady()) return;
    lastLiveRetry = now;
    if (dailyPending) publishMQTT(MQTT_PUB_EXIT_CARS, String(totalDailyCars), true);
    if (occupancyPending) publishMQTT(MQTT_PUB_INPARK_CARS, occupancyText(), true);
    if (showPending) publishMQTT(MQTT_PUB_SHOWTOTAL, String(totalShowCars), true);
}

void publishMQTT(const char *topic, const String &message) {
    publishMQTT(topic, message, false);
}







void KeepMqttAlive() {
    detectCar(); // Service captured exits between heartbeat publication groups.
    publishMagneticDiagnostics();
    inParkCars=carCounterCars-totalDailyCars;
    publishTimingConfig();
    publishOperatingSettings();
    publishMQTT(MQTT_PUB_ALARM, gateStuckAlarmActive ? "ALARM_GATE_STUCK" : "CLEAR", true);
    publishHourlySnapshot();
    detectCar();
    publishCountHealth();
    detectCar();
    publishRecordingCalendar();

    // ---- Heartbeat (retained, ONLY here) ----
    publishMQTT(MQTT_PUB_FIRMWARE, String(FWVersion), true);

    const String balance = occupancyText();
    publishMQTT(
        MQTT_PUB_HEARTBEAT,
        String("{\"boot\":\"") + bootTimestamp +
        "\",\"now\":\"" + getRtcTimestamp() +
        "\",\"exit\":" + totalDailyCars +
        ",\"entranceStamp\":" + String(entranceStamp) +
        ",\"inpark\":" + (balance=="unknown" ? String("null") : balance) +
        ",\"rssi\":" + WiFi.RSSI() +
        "}",
        true
    );

    // Shared environment service owns periodic publication and validity.

    // ---- Retained core counts ----
    publishMQTT(MQTT_PUB_EXIT_CARS,   String(totalDailyCars), true);
    publishMQTT(MQTT_PUB_INPARK_CARS, balance, true);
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
    if (String(topic)==String(topic_base_path)+"/Config/ackStorageRecovery") {
        acknowledgeStorageRecovery(message); return;
    }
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
    if (topicIs(topic,MQTT_SUB_CC_ENTER_TOTAL)) {
        uint32_t count;
        if (!parseCountCorrection(message, count)) return;
        carCounterCars = count;
        // Car owns this retained absolute count, including its scheduled resets.
        entranceDay = officialCountDate();
        entranceStamp = entranceDay ? rtc.now().unixtime() : 0;
        inParkCars = carCounterCars - totalDailyCars;
        publishMQTT(MQTT_PUB_INPARK_CARS, entranceDay ? String(inParkCars) : String("unknown"), true);
        return;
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
