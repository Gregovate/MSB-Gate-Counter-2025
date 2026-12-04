#define main count_recovery_scenarios
#include "count_recovery_test.cpp"
#undef main
#include <fstream>
bool trafficJournalDurable() { return nativeJournalEnabled; }
const char* storageCardHealth(const char* probe) { return probe; }
bool exportFails = false;
void fixtureShowExport() {
    if (!exportFails && persistCountState()) disk[fileName2] = std::to_string(totalShowCars);
}
#define saveShowTotal fixtureShowExport
#include "../src/services/GateDec4Season.cpp"
#undef saveShowTotal

int main(int argc, char** argv) {
    assert(argc == 3);
    const std::string mode = argv[2];
    nativeProduction = true;
    nativeJournalEnabled = true;
    seasonFolder = "/GC/2026";
    fileName2 = "/GC/2026/SHOWTOT.txt";
    disk[fileName2] = "4386";
    for (const char* name : {"ClosedCounts-20261202.bin","ClosedCounts-20261203.bin","CountState.a"}) {
        std::ifstream file(std::string(argv[1]) + "/" + name, std::ios::binary);
        assert(file);
        disk[countPath(name)] = {std::istreambuf_iterator<char>(file), {}};
    }
    disk[countPath("CountState.b")] = disk[countPath("ClosedCounts-20261203.bin")];
    rtc.current = DateTime(2026,12,4,11,10,0);
    assert(nativeJournal.open(true) && restoreCountState());
    assert(totalShowCars == 4386 && totalDailyCars == 0);
    if (mode == "cutoff") rtc.current = DateTime(2026,12,4,16,30,0);
    if (mode == "foreign") disk[countPath("ClosedCounts-20261203.bin")][20] ^= 1;
    if (mode == "patrol") { ++totalDailyCars; ++hourlyCount[11]; assert(persistCountState()); }
    if (mode == "new-count") { ++totalShowCars; assert(persistCountState()); }
    if (mode == "official") { ++officialHourly[11]; assert(persistCountState()); }
    if (mode == "export-failure") exportFails = true;
    if (mode == "stale-text") disk[fileName2] = "4000";
    const auto originalDisk = disk;
    const auto daily = totalDailyCars, season = totalShowCars;
    reconcileGateDec4Season();
    if (mode != "normal" && mode != "patrol" && mode != "export-failure") {
        assert(totalShowCars == season && totalDailyCars == daily && disk == originalDisk);
        assert(journalCorrectionNonce() == 0);
        return 0;
    }
    if (exportFails) {
        assert(std::string(gateDec4SeasonStatus()) == "CHECK_CORRECTED_EXPORT");
        assert(disk[fileName2] == "4386");
    } else { assert(std::string(gateDec4SeasonStatus()) == "VERIFIED"); }
    const auto nonce = journalCorrectionNonce(), sequence = nativeJournal.sequence();
    assert(nonce && totalShowCars == 4454 && totalDailyCars == daily);
    exportFails = false;
    reboot(); assert(nativeJournal.open(true) && restoreCountState()); reconcileGateDec4Season();
    assert(std::string(gateDec4SeasonStatus()) == "VERIFIED");
    assert(journalCorrectionNonce() == nonce && nativeJournal.sequence() == sequence);
    assert(totalDailyCars == daily && hourlyCount[11] == static_cast<unsigned>(daily));
    assert(verifyCurrentSDCheckpoint() && disk[fileName2] == "4454");
    for (const char* n : {"ClosedCounts-20261202.bin","ClosedCounts-20261203.bin"})
        assert(disk[countPath(n)] == originalDisk.at(countPath(n)));
}
