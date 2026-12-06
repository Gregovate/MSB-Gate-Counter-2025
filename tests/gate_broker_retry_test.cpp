// Run the production foreground reconnect path and its real asynchronous state
// transitions. Only the clock, task dispatcher, sockets and peripherals are fakes.
#include <cassert>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>
#include <atomic>
#include <cstdint>
#include "traffic/MqttTopics.h"

using String = std::string;
#define String(x) asString(x)
String asString(int n) { return std::to_string(n); }
String asString(const char* s) { return s; }
unsigned long ticks = 0;
unsigned long millis() { return ticks; }
constexpr int WL_CONNECTED=1, WHITE=1, line5=5, line6=6;
struct Wifi {
    bool up=true;
    int status() const { return up; }
    void begin(const char*,const char*) {}
    String SSID() { return "test"; }
    int RSSI() { return -45; }
    Wifi& localIP() { return *this; }
    String toString() { return "test"; }
} WiFi;
struct Multi { void addAP(const char*,const char*) {} } wifiMulti;
struct Display {
    void setTextSize(int) {} void setTextColor(int) {} void setCursor(int,int) {}
    void println(const char*) {} void display() {}
} display;
struct Console {
    void println(const char*) {} template<typename... T> void printf(const char*,T...) {}
} Serial;
constexpr const char* THIS_MQTT_CLIENT="gate-test";
struct Broker { const char *server; int port; const char *username, *password; };
const Broker mqtt_configs[]={{"primary",1883,"first","a"},{"second",1883,"second","b"},{"third",1883,"third","c"}};
int mqtt_servers_count=3;
bool available[3]{}, allowSubscribe=true;
void (*worker)(void*)=nullptr;
bool rejectTask=false;
constexpr int pdPASS=1;
int xTaskCreate(void(*fn)(void*),const char*,int,void*,int,void*) {
    assert(!worker);
    if (rejectTask) return 0;
    worker=fn;
    return pdPASS;
}
void vTaskDelete(void*) {}
void callback() {}
struct Client {
    int slot=-1, connectedSlot=-1, bytes=256;
    std::vector<int> attempts;
    void setServer(const char* server,int) {
        for (int i=0;i<mqtt_servers_count;++i) if (!std::strcmp(server,mqtt_configs[i].server)) slot=i;
    }
    void setCallback(void(*)()) {}
    bool setBufferSize(int n) { bytes=n; return true; }
    int getBufferSize() {return bytes;}
    void setSocketTimeout(int) {}
    bool connect(const char*,const char* name,const char* password) {
        assert(slot>=0 && !std::strcmp(name,mqtt_configs[slot].username));
        assert(!std::strcmp(password,mqtt_configs[slot].password));
        attempts.push_back(slot);
        connectedSlot=available[slot]?slot:-1;
        return connected();
    }
    bool subscribe(const char*) { return connected() && allowSubscribe; }
    bool publish(const char*,const char*,bool) { return connected(); }
    bool connected() {return connectedSlot>=0;}
    void disconnect() {connectedSlot=-1;}
    int state() {return connected()?0:-2;}
    void loop() {}
} mqtt_client;
struct Socket { void setReceiveLimit(int) {} } espGateCounter;
int totalDailyCars=0, lastBeamAState=0, lastBeamBState=0;
int snapshots=0, receivedDaily=-1;
String seasonFolder="/GC/2026";
const char* FWVersion="gate-test";
struct Clock {int now(){return 0;}} rtc;
int determineSeasonYear(int) {return 2026;}
String occupancyText(){return "unknown";}
void publishEnvironmentState() {}
void publishHello(const char*,const char*,bool) {}
void publishDebugEvent(const char*,const String&,bool) {}
void publishMQTT(const char* topic,const String& value,bool=false) {
    if (!std::strcmp(topic,MQTT_PUB_EXIT_CARS)) receivedDaily=std::stoi(value);
}
void KeepMqttAlive() {++snapshots;}
void serviceConnectedBroker();

#include "../src/services/MqttConnection.cpp"
#include "../src/services/NetworkService.cpp"

void service(unsigned seconds) {
    for (unsigned i=0;i<seconds*10;++i) {
        ticks+=100;
        checkWiFiConnection();
        if (worker) {auto run=worker;worker=nullptr;run(nullptr);}
    }
}
int main(int argc,char** argv) {
    assert(argc==2);
    const std::string scenario=argv[1];
    if (scenario=="park") {
        available[0]=true;
        service(20);
        assert(mqttOnline() && snapshots==1);
        available[0]=false;
        mqtt_client.disconnect();  // An established park connection goes away.
        service(45);
        assert(!mqttOnline());
        available[0]=true;
        totalDailyCars=283;
        service(25);
        assert(mqttOnline() && receivedDaily==283 && snapshots==2);
        auto status=gateMqttStatus();
        assert(status.brokerSlot==1 && status.failures>=3 && status.attempts==status.failures+2);
        assert(!std::strcmp(status.state,"CONNECTED"));
        WiFi.up=false;
        service(2);
        assert(!std::strcmp(gateMqttStatus().state,"WAITING_FOR_WIFI"));
        WiFi.up=true;
        service(2); // The TCP session can survive a short Wi-Fi interruption.
        assert(!std::strcmp(gateMqttStatus().state,"CONNECTED"));
        return 0;
    }
    if (scenario=="single") mqtt_servers_count=1;
    if (scenario=="allocation") rejectTask=true;
    if (scenario=="subscribe") allowSubscribe=false;
    if (scenario=="subscribe" || scenario=="allocation") available[0]=true;
    service(45);
    assert(!mqttOnline() && snapshots==0);
    if (scenario=="third" || scenario=="primary") {
        for (int slot:mqtt_client.attempts) std::printf("%d ",slot+1);
        std::puts("");std::fflush(stdout);
        assert(mqtt_client.attempts.size()>=3);
        assert(mqtt_client.attempts[0]==0 && mqtt_client.attempts[1]==1 && mqtt_client.attempts[2]==2);
    }
    int target=(scenario=="third")?2:0;
    available[target]=true;
    rejectTask=false; allowSubscribe=true;
    totalDailyCars=283; // Passages counted while reporting was offline.
    service(30);
    assert(mqttOnline() && mqtt_client.connectedSlot==target);
    assert(snapshots==1 && receivedDaily==283);
    mqtt_client.disconnect();
    totalDailyCars=291;
    service(30);
    assert(mqttOnline() && snapshots==2 && receivedDaily==291);
}
