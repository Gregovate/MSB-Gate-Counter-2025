import pathlib, shutil, subprocess, tempfile, unittest, re
ROOT=pathlib.Path(__file__).resolve().parents[1]
class CountRecovery(unittest.TestCase):
    def test_actual_count_service(self):
        compiler=shutil.which("g++")
        if not compiler: self.skipTest("g++ required for native fault-injection tests")
        with tempfile.TemporaryDirectory() as tmp:
            exe=str(pathlib.Path(tmp)/"counts")
            subprocess.run([compiler,"-std=c++17","-Wall","-Wextra","-Werror", "-I"+str(ROOT/"tests/count_stubs"),"-I"+str(ROOT/"include"),str(ROOT/"tests/count_recovery_test.cpp"),"-o",exe],check=True)
            subprocess.run([exe],check=True)
    def test_real_vehicle_event_survives_immediate_reboot(self):
        compiler=shutil.which("g++")
        if not compiler: self.skipTest("g++ required for native fault-injection tests")
        source=(ROOT/"src/services/VehicleDetector.cpp").read_text(encoding="utf-8")
        body=re.search(r"void countTheCar\(\) \{.*?^\}", source, re.S|re.M).group(0)
        harness='#define main recovery_scenarios\n#include "'+str(ROOT/"tests/count_recovery_test.cpp")+'"\n#undef main\n'+re.search(r'void recordOfficialVehicle\(\) \{.*?^\}',(ROOT/'src/services/ShowSummary.cpp').read_text(),re.S|re.M).group(0)+'\nvoid drawExitCount() {}\nvoid queuePassageExports(bool) {}\n'+body+\
            r"""
int main() {
    legacy();
    assert(restoreCountState());
    showTime=true;
    countTheCar();
    reboot();
    assert(restoreCountState());
    assert(totalDailyCars==41 && totalShowCars==401 && hourlyCount[16]==41);
    reboot();
    rtc.lost=true;
    assert(!restoreCountState());
    auto before=disk;
    auto pending=pendingVehicles;
    countTheCar();
    assert(pendingVehicles==pending+1 && disk==before && totalDailyCars==0);

    nativeProduction=true;
    // NVS must retain production pending passages independently of test counts.
    reboot();loadPendingVehicles();assert(pendingDurable && pendingVehicles==0);
    const int activationsBeforeLoss = vehicleActivations;
    const auto filesBeforeLoss = disk;
    // Inject accepted passages into the production handler with a failed RTC.
    // Only undated recovery may advance, including after a fresh RAM restart.
    for (int i=0; i<10; ++i) countTheCar();
    assert(vehicleActivations==activationsBeforeLoss+10);
    assert(pendingVehicles==10 && stringPrefs.at("prod:vehicles")=="10");
    assert(totalDailyCars==0 && totalShowCars==0 && officialDailyPassages()==0);
    for (auto n : hourlyCount) assert(n==0);
    assert(disk==filesBeforeLoss);
    reboot();loadPendingVehicles();assert(pendingVehicles==10);
    countTheCar();
    reboot();loadPendingVehicles();assert(pendingVehicles==11);
    rtc.lost=false;
    // Off-hours with a good clock and an unrestored baseline also needs a
    // recovery event. Do not seed a new daily or official series from zero.
    showTime=false;
    countTheCar();
    assert(pendingVehicles==12 && disk==filesBeforeLoss);
    assert(totalDailyCars==0 && totalShowCars==0 && officialDailyPassages()==0);
    reboot();
    assert(restoreCountState());
    showTime=false;
    auto daily=totalDailyCars;
    auto show=totalShowCars;
    rtc.current=DateTime(2026,11,4,10,0,0);
    auto hourly=hourlyCount[10];
    auto official=officialDailyPassages();
    auto events=vehicleActivations;
    messages.clear(); messageRetained.clear();
#ifdef HIGH
    auto greenBefore=greenWrites;
#endif
    countTheCar();
    assert(totalDailyCars==daily+1 && totalShowCars==show);
    bool publishedHour=false;
    for(size_t i=0;i<messages.size();++i) {
        if(messages[i].first=="hour/10" && messages[i].second==String(hourly+1))
            publishedHour=messageRetained[i];
    }
    assert(publishedHour);
    assert(hourlyCount[10]==hourly+1 && officialDailyPassages()==official);
    assert(vehicleActivations==events);
#ifdef HIGH
    assert(greenWrites==greenBefore+1);
#endif
    reboot();
    assert(restoreCountState() && totalDailyCars==daily+1);
    assert(hourlyCount[10]==hourly+1);
    rtc.current=DateTime(2026,11,4,17,10,0);
    assert(resetCountsForShow() && totalDailyCars==0);
    // Preserve season history and append one row through the real passage callback.
    fileName6="/GC/2026/ExitLog.csv";const std::string logPath="/GC/2026/ExitLog.csv";
    std::string seasonHistory;
    for(unsigned i=0;i<25000;++i)seasonHistory+="2026-11-03 17:30:00, 100, "+std::to_string(i+1)+", 50, 1000\n";
    disk[logPath]=seasonHistory;
    showTime=true;
    countTheCar();
    assert(totalDailyCars==1 && totalShowCars==show+1 && officialDailyPassages()==1);
    assert(vehicleActivations==events+1);
    assert(disk[logPath].compare(0,seasonHistory.size(),seasonHistory)==0);
    auto appended=disk[logPath].substr(seasonHistory.size());
    assert(!appended.empty() && appended.back()=='\n' && appended.find('\n')==appended.size()-1);
    assert(appended==std::string("2026-11-04 17:10:00, 100, 1, 99, 50, 1000\r\n"));
    showTime=false;
    countTheCar();
    assert(totalDailyCars==2 && totalShowCars==show+1 && officialDailyPassages()==1);
    assert(vehicleActivations==events+1);
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            cpp=pathlib.Path(tmp)/"event.cpp";cpp.write_text(harness)
            exe=str(pathlib.Path(tmp)/"event")
            subprocess.run([compiler,"-std=c++17","-Wall","-Wextra","-Werror","-I"+str(ROOT/"tests/count_stubs"),"-I"+str(ROOT/"include"),str(cpp),"-o",exe],check=True)
            subprocess.run([exe],check=True)
if __name__=="__main__": unittest.main()
