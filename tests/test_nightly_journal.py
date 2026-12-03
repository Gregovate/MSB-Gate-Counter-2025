"""Exercise the production scheduler with the existing flash/archive fixtures."""
import hashlib
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class NightlyJournal(unittest.TestCase):
    def test_window_and_interrupted_reclamation(self):
        service = (ROOT / 'src/services/TrafficJournal.cpp').read_text()
        method = re.search(r'void serviceTrafficJournal\([^)]*\).*?^}', service, re.S | re.M)[0]
        fixture = r"""
#include <fstream>
#define main journal_store_tests
#include "journal_store_test.cpp"
class String;
#include "traffic/TrafficJournal.h"
#undef main
Flash flash; traffic::JournalStore<Flash> journal(flash); Archive sd;
namespace fs { struct SDFS {}; } fs::SDFS SD;
namespace traffic { template<class F> struct SdJournalArchive {
    SdJournalArchive(F&,int,const char*,unsigned){}
    bool storeVerified(const JournalRecord& r){return sd.storeVerified(r);}
    bool isVerified(const JournalRecord& r){return sd.isVerified(r);}
}; }
struct TestWorker : traffic::SdJournalArchive<fs::SDFS> {
    TestWorker():SdJournalArchive(SD,2026,"GC",0){}
    void configure(unsigned,const char*,unsigned){}
    void invalidate(){}
    bool busy()const{return false;}
    bool pending()const{return false;}
} archiveWorker;
unsigned currentTimeMinute=0,minute=0,ticks=0,lastArchiveMs=0,archivedThrough=0,bootId=1;
bool opened=true,rtcReady=true,sdAvailable=true;
const char *archiveHealth="",*health="";
struct DateTime {
    bool isValid(){return true;} int hour(){return ::minute/60;} int minute(){return ::minute%60;} int year(){return 2026;}
    int month(){return 12;} int day(){return 3;} unsigned unixtime(){return 1796277600;}
};
struct { bool lostPower(){return false;} DateTime now(){return {};} } rtc;
struct {unsigned floor=0;} session;
const char* storeHealth(){return "OK";} bool productionBlocked(){return false;}
int recordingYear(){return 2026;} bool countsReady(){return true;}
const char* root(){return "GC";} unsigned millis(){return ticks+=101;}
bool productionActive(){return false;}
void serviceCleanNight(){}
METHOD
// Drive the actual night worker after an append first reports a full journal.
int exerciseFullJournal() {
    const unsigned capacity = 2 * journalSlots;
    JournalEvent vehicle{};
    vehicle.kind = 1;
    assert(journal.open(true));
    for (unsigned n = 1; n <= capacity; ++n)
        assert(journal.append(vehicle, showCounts(n)) == JournalAppend::Durable);
    const auto full = flash.bytes;
    assert(journal.append(vehicle, showCounts(capacity + 1)) == JournalAppend::Full);

    currentTimeMinute = minute = 900;
    serviceTrafficJournal();
    assert(sd.files.empty() && flash.bytes == full);
    currentTimeMinute = minute = 0;
    for (unsigned i = 0; i < capacity; ++i) serviceTrafficJournal();
    assert(sd.files.size() == capacity && flash.bytes == full);

    // A mismatch on the independent bank readback must block retirement.
    const auto first = sd.files.at(1);
    sd.files.at(1).event.kind ^= 1;
    serviceTrafficJournal();
    assert(flash.bytes == full);
    sd.files.at(1) = first;
    for (unsigned i = 0; i < capacity + 2 * journalBankBytes / 4096 + 10; ++i) serviceTrafficJournal();
    if (journal.availableSlots() != capacity - 1)
        std::cerr << "Full-journal worker: " << archiveHealth << ", free=" << journal.availableSlots() << '\n';
    assert(journal.availableSlots() == capacity - 1);
    const auto checkpoint = showCounts(capacity);
    assert(journal.open(true));
    assert(memcmp(journal.snapshot(), &checkpoint, sizeof(checkpoint)) == 0);
    for (unsigned n = 1; n <= capacity; ++n) {
        const auto saved = showCounts(n);
        assert(memcmp(&sd.files.at(n).counts, &saved, sizeof(saved)) == 0);
    }
    assert(journal.append(vehicle, showCounts(capacity + 1)) == JournalAppend::Durable);

    // A real flash read failure must still stop archive work.
    const auto beforeReadFailure = flash.bytes;
    flash.failRead = true;
    serviceTrafficJournal();
    assert(std::string(archiveHealth) == "FLASH_NOT_READY" && flash.bytes == beforeReadFailure);
    return 0;
}
int exerciseCatchUp(const char* path) {
    const JournalCatchUp recovery{20261203, 990, 1626, 4068};
    if (std::string(path) == "--synthetic") {
        // Give a synthetic image the same sequence range and bank layout as the repair.
        assert(journal.open(true));
        auto baseline = counts(0);
        baseline.date=20261203; baseline.show=3924; baseline.checksum=countChecksum(baseline);
        JournalEvent event{}; event.kind=3;
        assert(journal.append(event, baseline)==JournalAppend::Durable);
        auto seed=*journal.latest(); seed.sequence=1626;
        seed.checksum=journalHash(&seed, offsetof(JournalRecord, checksum));
        memcpy(flash.bytes.data()+journalHeaderBytes, &seed, sizeof(seed));
        assert(journal.open(true));
        while (journal.sequence()<4068) assert(journal.append(event, baseline)==JournalAppend::Durable);
    } else {
        std::ifstream image(path, std::ios::binary);
        assert(image.read(reinterpret_cast<char*>(flash.bytes.data()), flash.bytes.size()));
    }
    assert(journal.open(true));
    assert(journal.availableSlots()==807 && journal.oldestRetainedSequence()==1626);
    auto expected=*journal.snapshot();
    assert(expected.daily==0 && expected.show==3924);
    for (unsigned i=0; i<3; ++i) {
        JournalEvent passage{}; passage.kind=1;
        ++expected.sequence; ++expected.daily; ++expected.hourly[11];
        expected.checksum=countChecksum(expected);
        assert(journal.append(passage, expected)==JournalAppend::Durable);
    }
    Archive original;
    assert(journal.replay(original) && original.files.size()==2446);
    assert(journal.availableSlots()==804);
    const auto pending=journal.pendingCount(), nonce=journal.correctionNonce();
    currentTimeMinute=minute=670;
    serviceTrafficJournal(); // Routine schedule, including Car, still defers.
    const JournalCatchUp wrongDate{20261204, 990, 1626, 4068};
    serviceTrafficJournal(&wrongDate);
    const JournalCatchUp wrongBacklog{20261203, 990, 8000, 9000};
    serviceTrafficJournal(&wrongBacklog);
    currentTimeMinute=989; minute=990; serviceTrafficJournal(&recovery);
    assert(sd.files.empty() && journal.availableSlots()==804);
    currentTimeMinute=minute=670;
    sdAvailable=false; serviceTrafficJournal(&recovery); sdAvailable=true;
    rtcReady=false; serviceTrafficJournal(&recovery); rtcReady=true;
    assert(sd.files.empty());
    sd.files[1626]={}; // A conflicting file must never be overwritten or cause erasure.
    const auto unchanged=flash.bytes;
    serviceTrafficJournal(&recovery);
    assert(sd.files[1626].sequence==0 && flash.bytes==unchanged);
    assert(std::string(archiveHealth)=="SD_WRITE_VERIFY_FAILED_RETRY");
    sd.files.clear();
    for (unsigned pass=0; pass<6500 && journal.availableSlots()!=3249; ++pass) {
        serviceTrafficJournal(&recovery);
    }
    assert(journal.availableSlots()==3249 && sd.files.size()==2447);
    for (const auto& entry : original.files) assert(sd.isVerified(entry.second));
    assert(sd.isVerified(*journal.latest()) && journal.latest()->event.kind==3);
    assert(journal.open(true) && memcmp(&expected, journal.snapshot(), sizeof(expected))==0);
    assert(journal.pendingCount()==pending && journal.correctionNonce()==nonce);
    const auto finished=flash.bytes;
    serviceTrafficJournal(&recovery);
    assert(std::string(archiveHealth)=="DEFERRED_UNTIL_MIDNIGHT" && flash.bytes==finished);
    std::cout << "PASS: 2446 records byte-verified, 3249 free, retained daily 3 and season 3924 after reopen\n";
    return 0;
}
int main(int argc, char** argv){
    if (argc==2 && std::string(argv[1])=="--full") return exerciseFullJournal();
    if (argc==2) return exerciseCatchUp(argv[1]);
    assert(journal.open(true)); traffic::JournalEvent e{};e.kind=1;
    for(unsigned n=1;n<=1250;++n)assert(journal.append(e,counts(n))==JournalAppend::Durable);
    currentTimeMinute=minute=1439;serviceTrafficJournal();assert(sd.files.empty());
    currentTimeMinute=minute=0;rtcReady=false;serviceTrafficJournal();assert(sd.files.empty());
    rtcReady=true;for(unsigned i=0;i<1250;++i)serviceTrafficJournal();
    assert(sd.files.size()==1250);serviceTrafficJournal();serviceTrafficJournal();
    serviceTrafficJournal(); // First verification slice.
    currentTimeMinute=359;minute=360;auto before=flash.bytes;
    for(unsigned i=0;i<1300;++i)serviceTrafficJournal();
    assert(before==flash.bytes && journal.availableSlots()<3249);
    currentTimeMinute=minute=0;
    for(unsigned i=0;i<1500;++i)serviceTrafficJournal();
    assert(journal.availableSlots()==3249 && journal.snapshot()->daily==1250);
}
"""
        with tempfile.TemporaryDirectory() as directory:
            src = Path(directory) / 'scheduler.cpp'
            src.write_text(fixture.replace('METHOD', method))
            exe = src.with_suffix('')
            subprocess.run(['g++', '-std=c++17', '-O2', '-Werror', '-Wall', '-Wextra',
                            '-I'+str(ROOT/'include'), '-I'+str(ROOT/'tests'),
                            str(src), '-o', str(exe)], check=True)
            subprocess.run([str(exe)], check=True)
            subprocess.run([str(exe), '--full'], check=True)
            subprocess.run([str(exe), '--synthetic'], check=True)
            # Optional read-only replay of the exact Gate repair image on the incident laptop.
            image = os.environ.get('GATE_DEC2_TEST_IMAGE')
            if image:
                self.assertEqual(hashlib.sha256(Path(image).read_bytes()).hexdigest(),
                                 'd9a8aa88c43713b73155b2bde7a0438b8df42d088df43ea1ed2f8a6064346c0c')
                subprocess.run([str(exe), image], check=True)
