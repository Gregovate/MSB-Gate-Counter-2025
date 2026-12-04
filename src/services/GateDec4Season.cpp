#include "traffic/Firmware.h"
#include "traffic/GateDec4Season.h"

namespace {
const char* result = "OUTSIDE_WINDOW";
constexpr uint32_t oldSeason = 4386;
constexpr uint32_t newSeason = 4454;

// Match the two checksum-valid closed-day records in Greg's December 4 SD ZIP.
bool matchesGateClose(const char* path, uint32_t date, uint32_t checksum) {
    File file = recordingOpen(path, FILE_READ);
    traffic::CountRecord record{};
    return file && file.size() == sizeof(record) &&
           file.read(reinterpret_cast<uint8_t*>(&record), sizeof(record)) == sizeof(record) &&
           traffic::validCountRecord(record) && record.date == date && record.checksum == checksum;
}

bool gateSeasonTextEquals(const char* expected) {
    File file = recordingOpen("/GC/2026/SHOWTOT.txt", FILE_READ);
    char text[4];
    return file && file.size() == sizeof(text) &&
           file.read(reinterpret_cast<uint8_t*>(text), sizeof(text)) == sizeof(text) &&
           !memcmp(text, expected, sizeof(text));
}
}

const char* gateDec4SeasonStatus() { return result; }

void reconcileGateDec4Season() {
    if (!countEventClockValid() || !productionActive()) return;
    const DateTime now = rtc.now();
    if (now.year() != 2026 || now.month() != 12 || now.day() != 4 ||
        now.hour()*60 + now.minute() >= 16*60 + 30 || !officialSeriesCanStart()) return;

    result = "CHECK_STORAGE";
    if (!sdAvailable || !trafficJournalDurable() || !productionCardMatches() ||
        strcmp(storageCardHealth("OK"), "OK") || journalPendingVehicles() ||
        !countEventCanApply() || !verifyCurrentSDCheckpoint()) return;
    result = "CHECK_DEC2_DEC3_CLOSE";
    if (!matchesGateClose("/GC/2026/ClosedCounts-20261202.bin", 20261202, 0xc8773e76U) ||
        !matchesGateClose("/GC/2026/ClosedCounts-20261203.bin", 20261203, 0x362ddb38U)) return;

    result = "CHECK_DEC4_COUNTS";
    const auto* flash = latestTrafficSnapshot();
    if (!flash || !traffic::validCountRecord(*flash) || flash->date != 20261204 ||
        !officialCountsComplete || !flash->officialComplete || flash->showResetDate ||
        flash->daily != static_cast<uint32_t>(totalDailyCars) ||
        flash->show != static_cast<uint32_t>(totalShowCars)) return;
    for (unsigned hour = 0; hour < 24; ++hour) {
        if (flash->official[hour] || officialHourly[hour] || flash->hourly[hour] != hourlyCount[hour]) return;
    }
    // Use a fixed nonce from the start of Dec 4. A reboot after the journal
    // commit can finish export without applying the adjustment a second time.
    const auto nonce = DateTime(2026,12,4,0,0,0).unixtime();
    if (flash->show == oldSeason) {
        if (!gateSeasonTextEquals("4386") || journalCorrectionNonce() >= nonce) return;
        result = "FLASH_CORRECTION_FAILED";
        if (!correctCountState(false, newSeason, nonce)) return;
    } else if (flash->show != newSeason) {
        return;
    }
    result = "CHECK_CORRECTED_EXPORT";
    if (!gateSeasonTextEquals("4454")) saveShowTotal();
    if (totalShowCars == static_cast<int>(newSeason) && verifyCurrentSDCheckpoint() &&
        gateSeasonTextEquals("4454")) result = "VERIFIED";
}
