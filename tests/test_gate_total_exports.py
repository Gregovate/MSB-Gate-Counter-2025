"""Run Gate's aggregate scheduling and file writers against short SD writes."""
from pathlib import Path
import subprocess
import tempfile
import unittest


class GateTotalExports(unittest.TestCase):
    def test_latest_totals_and_retry(self):
        root = Path(__file__).resolve().parents[1]
        service = (root / 'src/services/StorageService.cpp').read_text()
        begin = service.index('namespace {\nbool dailyExportPending')
        end = service.index('void saveDayOfMonth()', begin)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'gate.cpp'
            path.write_text(r"""
#include <cassert>
#include <string>
#include <map>
using std::size_t;
struct String : std::string {
    using std::string::string;
    String(int n) : std::string(std::to_string(n)) {}
};
const char* fileName1="daily"; const char* fileName2="show";
bool sdAvailable=true, shortWrite=false;
int totalDailyCars=0, totalShowCars=3924, hourSnapshots=0, checkpoints=0;
unsigned long ticks=0;
std::map<std::string,std::string> files;
unsigned long millis(){return ticks;}
bool countsReady(){return true;}
void saveHourlyCounts(){++hourSnapshots;}
void serviceHourlyCsv(){}
int storageIncidents=0;
void noteStorageIncident(const char*){++storageIncidents;}
void saveDailyTotal(); void saveShowTotal();
bool persistCountState(){++checkpoints;return true;}
bool commitCountJournal(){return true;}
void publishStateExitInPark(){}
void publishMQTT(const char*,const String&,bool){}
#define MQTT_PUB_SHOWTOTAL "show"
#define FILE_WRITE "w"
#define F(s) s
struct File {
    const char* path=nullptr;
    explicit operator bool()const{return path;}
    size_t print(const String& value){
        files[path]=shortWrite?"":value.c_str();
        return files[path].size();
    }
    void close(){}
} myFile;
File recordingOpen(const char* path,const char*){return File{path};}
struct {void print(const char*){} void println(const char*){}} Serial;
""" + service[begin:end] + r"""
int main(){
    for (int i=0;i<3;++i){++totalDailyCars;++totalShowCars;queuePassageExports(true);}
    ++totalDailyCars;queuePassageExports(false);
    assert(hourSnapshots==3 && files.empty() && checkpoints==0);
    ticks=1000;shortWrite=true;servicePassageExports();assert(dailyExportPending);
    shortWrite=false;servicePassageExports();assert(files.at("show")=="3927");
    sdAvailable=false;ticks=2000;servicePassageExports();assert(dailyExportPending);
    ++totalDailyCars;queuePassageExports(false);
    sdAvailable=true;servicePassageExports();
    assert(files.at("daily")=="5" && !dailyExportPending && !showExportPending);
    assert(checkpoints==3);
}
""")
            exe = path.with_suffix('')
            subprocess.run(['g++', '-std=c++17', '-Wall', '-Wextra', '-Werror',
                            str(path), '-o', str(exe)], check=True)
            subprocess.run([exe], check=True)
