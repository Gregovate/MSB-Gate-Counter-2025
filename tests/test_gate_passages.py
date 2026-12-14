"""Exercise the real Gate capture ring, threshold changes and exit adapter."""
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
HOST_STUBS = r'''#pragma once
#include <string>
#include <cassert>
#include <cstdint>
#include <iostream>
#define HIGH 1
#define LOW 0
#define FILE_APPEND "a"
#include <cstring>
#include <vector>
#include "traffic/LivePassage.h"
constexpr int beamAPin=32,beamBPin=33;
uint32_t ticks=100;
unsigned long millis(){return ticks;}
#define DRAM_ATTR
#define IRAM_ATTR
#define ESP_OK 0
#define ESP_INTR_FLAG_IRAM 1024
#define GPIO_INTR_ANYEDGE 3
using gpio_num_t=int;
using portMUX_TYPE=int;
#define portMUX_INITIALIZER_UNLOCKED 0
#define portENTER_CRITICAL_ISR(p) ((void)(p))
#define portEXIT_CRITICAL_ISR(p) ((void)(p))
#define portENTER_CRITICAL(p) ((void)(p))
#define portEXIT_CRITICAL(p) ((void)(p))
int gpio_install_isr_service(int){return 0;}
int gpio_set_intr_type(int,int){return 0;}
int gpio_isr_handler_add(int,void(*)(void*),void*){return 0;}
struct {uint32_t in=0;struct{uint32_t val=0;}in1;}GPIO;
int64_t esp_timer_get_time(){return uint64_t(ticks)*1000;}
struct DateTime {
 uint32_t epoch;explicit DateTime(uint32_t e=1795453200):epoch(e){}
 uint32_t unixtime(){return epoch;}bool isValid(){return true;}int year(){return 2026;}
};
struct {DateTime now(){return DateTime();}bool lostPower(){return false;}}rtc;
bool rtcReady=true;
int recordingYear(){return 2026;}
struct String:std::string{using std::string::string;String(const std::string&s):std::string(s){}String(unsigned long n):std::string(std::to_string(n)){}String(uint32_t n):std::string(std::to_string(n)){}};
int digitalRead(int pin){return (GPIO.in1.val>>(pin-32))&1;}
#define topic_base_path "counter"
#include "traffic/BeamCapture.h"
bool loggingEnabled=false,gateStuckAlarmActive=false,abTimeoutLogged=false;
int totalDailyCars=0;
unsigned long debounceDelay=50,firstBeamHealth_ms=0,secondBeamHealth_ms=0,gateCounterTimeout=60000;
unsigned long minActivationDuration=100,maxABFollow_ms=900,carDetectMS=1000,lastCarDetected_ms=0;
unsigned long timeToPassMS=0,abFollow_ms=0,timeBetweenCars_ms=0,loggedBetween=0;
std::vector<uint32_t> countedAt;
uint32_t loggedClear=0;
void setTrafficVehicleEvent(uint32_t at,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t gap){
    countedAt.push_back(at);
    loggedClear=gap;
}
unsigned marked=0;
void sampleMagneticDiagnostics(bool,bool){}
void markMagneticBeamVehicle(){++marked;}
bool productionActive(){return false;}bool productionBlocked(){return false;}bool officialShowNow(){return false;}
struct SerialMock{template<class...T>void printf(const char*,T...){}template<class T>void println(T){}} Serial;
struct File{operator bool(){return false;}template<class...T>void printf(const char*,T...){}void close(){}};
String fileName10="trace";File recordingOpen(const String&,const char*){return {};}
std::string lastTiming;
void publishMQTT(const char* topic,const String& msg,bool=false){
 if(std::string(topic)=="msb/traffic/GateCounter/Sensors/lastExitTiming")lastTiming=msg;
}
#define MQTT_PUB_BEAM_A_STATE "A"
#define MQTT_PUB_BEAM_B_STATE "B"
bool connected=true;
bool mqttOnline(){return connected;}
uint32_t esp_random(){return 424242;}
struct Client {
 std::vector<int> reports;
 std::vector<std::string> snapshots;
 int failNext=0;
 bool publish(const char* topic,const char* value,bool retained){
   assert(retained);
   if(failNext>0 && --failNext==0)return false;
   if(!strcmp(topic,"counter/Sensors/beamRaw")){snapshots.emplace_back(value);return true;}
   assert(!strcmp(topic,"A") || !strcmp(topic,"B"));
   reports.push_back((topic[0]=='B'?2:0)+(value[0]=='1'));return true;
 }
}mqtt_client;
#define MQTT_PUB_BEAM_AB_MS "ab"
#define MQTT_PUB_BEAM_B_BROKEN_MS "bms"
#define MQTT_PUB_BETWEENCARS_MS "gap"
#define MQTT_PUB_ALARM "alarm"
#define MQTT_PUB_TTP "ttp"
#define MQTT_COUNTER_LOG "log"
'''

HARNESS = r'''void captureForLater(uint32_t t,bool a,bool b){
 ticks=t;
 const unsigned bits=unsigned(a)|(unsigned(b)<<1);
 if(GPIO.in1.val!=bits){GPIO.in1.val=bits;captureEdge(nullptr);}
}
void sample(bool a,bool b,uint32_t t){
 captureForLater(t,a,b);detectCar();ticks=t+60;detectCar();
}
void car(unsigned long t){sample(1,0,t);sample(1,1,t+200);sample(0,1,t+900);sample(0,0,t+1100);}
int main(){
 initializeBeamCapture(beamAPin,beamBPin);
 startPresentationReader(carDetectMS);
 applyOperatingDetector(60000,500);
 publishCurrentBeamLevels(true);
 sample(0,0,100);sample(1,0,1000);sample(1,1,1300);
 sample(1,1,61000);assert(gateStuckAlarmActive && totalDailyCars==0);
 sample(0,1,62000);sample(1,1,120000); // A rebreak alone cannot add a car
 sample(1,1,583000);assert(totalDailyCars==0 && gateStuckAlarmActive);
 sample(1,0,583500);assert(totalDailyCars==1 && passage.active && passage.fromQueuedA && passage.start==120051);
 sample(1,0,584000);assert(totalDailyCars==1);sample(0,0,584500);
 for(unsigned i=0;i<100;++i)car(585000+i*1300);
 assert(totalDailyCars==101 && loggedBetween==1300 && !gateStuckAlarmActive);
 // All raw transitions arrive while foreground storage is stalled.
 unsigned beforeStall=totalDailyCars; const auto beforeReports=mqtt_client.reports.size();assert(beforeReports>0);
 for(unsigned i=0;i<100;++i){unsigned t=2000000+i*1300;captureForLater(t,1,0);captureForLater(t+200,1,1);captureForLater(t+900,0,1);captureForLater(t+1100,0,0);}
 ticks=2200000;detectCar();assert(totalDailyCars==int(beforeStall+100));
 assert(timeBetweenCars_ms==1300);assert(lastTiming=="200,700,1100");
 // Telemetry can catch up after accounting, in order, independently of the count.
 for(unsigned i=0;i<410;++i) detectCar();
 assert(mqtt_client.reports.size()==beforeReports+400);
 sample(1,0,2300000);assert(mqtt_client.reports.back()==1);
 mqtt_client.failNext=1;captureForLater(2300400,0,0);detectCar();
 assert(mqtt_client.reports.back()==1);
 detectCar();assert(mqtt_client.reports.back()==0);
 // B arrives before the A deadline and stays blocked through it.
 // Run once with ordinary repeated polls and once with no foreground polls.
 const int baseline=totalDailyCars;
 sample(1,0,2400000);sample(1,1,2400060); // B rises before the A minimum
 sample(1,1,2400120);sample(0,0,2400800);
 assert(totalDailyCars==baseline+1);
 captureForLater(2410000,1,0);captureForLater(2410060,1,1);
 captureForLater(2410800,0,0);ticks=2411000;detectCar();
 assert(totalDailyCars==baseline+2);
 for(unsigned i=0;i<100;++i){
   unsigned t=2500000+i*10000;
   captureForLater(t,1,0);captureForLater(t+60,1,1);
   captureForLater(t+750,0,1);captureForLater(t+1200,0,0);
 }
 ticks=3500000;detectCar();assert(totalDailyCars==baseline+102 && loggedBetween==10000);
 // B was stuck, but the following car arrived at A just before B cleared.
 // X's alarm must clear without waiting for Y to leave. Y starts at its own A.
 sample(1,0,3510000);sample(1,1,3510200);sample(0,1,3511200);
 sample(0,1,3571000);assert(gateStuckAlarmActive);
 sample(1,1,3571250);sample(1,0,3571550);
 assert(!gateStuckAlarmActive && totalDailyCars==baseline+103);
 sample(1,1,3571950);sample(0,1,3572200);sample(0,0,3572500);
 assert(totalDailyCars==baseline+104 && loggedClear==0 && timeToPassMS==1250);
 assert(lastTiming=="700,250,1250");
 assert(marked==unsigned(totalDailyCars) && !beamCaptureDropped());
 std::cout<<"PASS: Gate 582-second hold, residual A, one count, 100 closely spaced cars and current-event spacing\n";
}
'''


def gate_source():
    # Replace persistence only. The production capture, debouncer, passage
    # policy, time-of-event assignment and MQTT beam publisher all run.
    services = ROOT / 'src/services'
    source = (services / 'VehicleDetector.cpp').read_text(encoding='utf-8')
    source, edits = re.subn(r'void countTheCar\(\) \{.*?^\}',
        'void countTheCar(){++totalDailyCars; loggedBetween=timeBetweenCars_ms;}',
        source, count=1, flags=re.S | re.M)
    assert edits == 1
    mqtt = (services / 'MqttService.cpp').read_text(encoding='utf-8')
    settings = re.search(r'void applyOperatingDetector\(.*?^\}', mqtt, re.M | re.S).group()
    return source + '\n' + settings + '\n'


class GatePassages(unittest.TestCase):
    def test_real_gate_detector(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            for folder in ('traffic', 'driver', 'soc'):
                (p / folder).mkdir()
            for stub in ('driver/gpio.h', 'soc/gpio_struct.h', 'esp_intr_alloc.h',
                         'esp_timer.h', 'esp_system.h', 'traffic/MagneticDiagnostics.h'):
                (p / stub).touch()
            (p / 'traffic/Firmware.h').write_text(HOST_STUBS, encoding='utf-8')
            capture = (ROOT / 'src/services/BeamCapture.cpp').as_posix()
            program = '#include "' + capture + '"\n' + gate_source() + HARNESS
            exe = str(p / 'gate.exe')
            subprocess.run(['g++', '-std=c++17', '-Wall', '-Wextra', '-Werror',
                            '-I', str(p), '-I', str(ROOT/'include'), '-x', 'c++',
                            '-', '-o', exe], input=program, text=True, check=True)
            subprocess.run([exe], check=True)
