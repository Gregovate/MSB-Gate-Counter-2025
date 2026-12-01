"""Run the installed MQTT entrance handler and occupancy formatter using a host clock."""
from pathlib import Path
import subprocess
import tempfile
import unittest


class RetainedEntrance(unittest.TestCase):
    def test_reconnect_closing_and_resets(self):
        root = Path(__file__).resolve().parents[1]
        source = (root / 'src/services/MqttService.cpp').read_text()
        validity = source[source.index('namespace {'):source.index('void publishMQTT(')]
        parser = source[source.index('bool parseCountCorrection'):source.index('void callback')]
        handler = source[source.index('    if (topicIs(topic,MQTT_SUB_CC_ENTER_TOTAL))'):
                         source.index('    if (topicIs(topic,MQTT_SUB_LOGGING))')]
        program = r'''
#include <cassert>
#include <cstdint>
#include <cstring>
#include <string>
struct String : std::string {
    using std::string::string;
    String(int n) : std::string(std::to_string(n)) {}
};
int carCounterCars=0, totalDailyCars=0, inParkCars=0;
uint32_t day=20261130;
uint32_t officialCountDate(){return day;}
struct Clock { Clock& now(){return *this;} uint32_t unixtime(){return 1796000000;} } rtc;
const char *MQTT_SUB_CC_ENTER_TOTAL="EnterTotal", *MQTT_PUB_INPARK_CARS="InParkCars";
bool topicIs(const char* a,const char* b){return strcmp(a,b)==0;}
void publishMQTT(const char* topic,const String&,bool retained){
    assert(retained && topicIs(topic,MQTT_PUB_INPARK_CARS));
}
''' + validity + parser + 'void receive(const char* topic,const char* message){\n' + handler + r'''
}
int main(){
    resetEntranceSubscription();
    receive("EnterTotal","999"); // An old broker-retained number alone proves nothing.
    assert(occupancyText()=="unknown");
    totalDailyCars=96;
    receive("EnterTotal","100");
    assert(occupancyText()=="4");
    receive("EnterTotal","100");
    receive("EnterTotal","-1"); receive("EnterTotal","2147483648");
    assert(occupancyText()=="4");
    for(int left=3;left>=0;--left){
        ++totalDailyCars; // No intervening Car messages through closing.
        assert(occupancyText()==String(left));
    }
    ++day; totalDailyCars=0;
    assert(occupancyText()=="unknown");
    receive("EnterTotal","0");
    assert(occupancyText()=="0");
    receive("EnterTotal","9"); totalDailyCars=4;
    receive("EnterTotal","0"); // Car pre-show reset precedes Gate reset.
    assert(occupancyText()=="-4");
    receive("EnterTotal","3"); totalDailyCars=0;
    assert(occupancyText()=="3");
    resetEntranceSubscription();
    receive("EnterTotal","3"); assert(occupancyText()=="unknown");
    receive("EnterTotal","3"); assert(occupancyText()=="3");
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'occupancy.cpp'
            path.write_text(program)
            exe = path.with_suffix('')
            subprocess.run(['g++','-std=c++11','-Wall','-Wextra','-Werror',str(path),'-o',str(exe)],check=True)
            subprocess.run([exe],check=True)
