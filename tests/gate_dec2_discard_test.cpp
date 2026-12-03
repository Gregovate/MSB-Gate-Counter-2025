#define main journal_store_fixture
#include "journal_store_test.cpp"
#undef main
#include "traffic/GateDec2Discard.h"
#include <fstream>

int main(int argc, char** argv) {
    Flash base;
    JournalStore<Flash> j(base);
    assert(j.open(true));
    JournalEvent event{}; event.kind=1;
    if (argc == 3) {
        std::ifstream image(argv[2], std::ios::binary);
        assert(image.read(reinterpret_cast<char*>(base.bytes.data()), base.bytes.size()));
    } else {
        // Use real bank markers in an otherwise synthetic repaired partition.
        for (unsigned n=0; n<journalSlots+2; ++n) assert(j.append(event,counts(n))==JournalAppend::Durable);
        for (unsigned n=0; n<journalSlots; ++n) {
            JournalRecord r{};
            uint32_t at=journalHeaderBytes+n*sizeof(r);
            memcpy(&r,base.bytes.data()+at,sizeof(r));r.sequence=1626+n;
            r.checksum=journalHash(&r,offsetof(JournalRecord,checksum));
            memcpy(base.bytes.data()+at,&r,sizeof(r));
        }
        std::ifstream markers(argv[1], std::ios::binary);
        assert(markers.read(reinterpret_cast<char*>(base.bytes.data()+journalBankBytes+journalHeaderBytes),2*sizeof(JournalRecord)));
    }
    assert(j.open(true));
    auto expect=*j.snapshot();
    expect.sequence+=2000; expect.date=20261203; expect.daily=0;expect.show=3924;expect.officialComplete=1;
    std::fill(std::begin(expect.official),std::end(expect.official),0);
    for(unsigned i=0;i<10;++i) {
        ++expect.daily; ++expect.hourly[15]; ++expect.sequence; expect.checksum=countChecksum(expect);
        assert(j.append(event,expect)==JournalAppend::Durable);
    }
    const auto parked=base.bytes;
    auto finish=[&](Flash& f){
        f.budget=-1;f.eraseBudget=-1;
        assert(gate_dec2::clearRepairedHistory(f,1796300000));
        JournalStore<Flash> reopened(f);
        assert(reopened.open(true) && reopened.availableSlots()==3249);
        assert(reopened.latest()->sequence==4079 && reopened.latest()->event.kind==3);
        assert(!memcmp(&expect,reopened.snapshot(),sizeof(expect)));
        auto completed=f.bytes;
        assert(gate_dec2::clearRepairedHistory(f,1796300020) && completed==f.bytes);
        assert(reopened.append(event,expect)==JournalAppend::Durable && reopened.latest()->sequence==4080);
    };
    Flash test=base;finish(test);
    for (int cut : {0,1,27,28,31,32,39,63,64,72,375,383,384,389,407,415,416}) {
        test=base;test.budget=cut;gate_dec2::clearRepairedHistory(test,1796300000);finish(test);
    }
    for (int cut : {0,1,32,127,128,129,255}) {
        test=base;test.eraseBudget=cut;gate_dec2::clearRepairedHistory(test,1796300000);finish(test);
    }
    // Keep unmatched generations and any new official show counts.
    auto alter=[&](uint32_t addr, bool official){
        auto data=base;
        JournalRecord r{};memcpy(&r,data.bytes.data()+addr,sizeof(r));
        if(official){r.counts.official[15]++;r.counts.checksum=countChecksum(r.counts);}
        else r.event.flags^=1;
        r.checksum=journalHash(&r,offsetof(JournalRecord,checksum));memcpy(data.bytes.data()+addr,&r,sizeof(r));
        const auto initial=data.bytes;
        assert(!gate_dec2::clearRepairedHistory(data,1796300000) && data.bytes==initial);
    };
    alter(journalBankBytes+journalHeaderBytes,false);
    const uint32_t used=journalSlots-j.availableSlots();
    alter(journalBankBytes+journalHeaderBytes+(used-1)*sizeof(JournalRecord),true);
    // An independently accepted season correction and pending vehicles survive.
    test=base;
    JournalStore<Flash> withCorrection(test);assert(withCorrection.open(true));
    expect.show=3992; ++expect.sequence; expect.checksum=countChecksum(expect);
    withCorrection.carryPending(2);
    JournalEvent correction{};correction.kind=6;correction.correctionEpoch=1796300000;
    assert(withCorrection.append(correction,expect)==JournalAppend::Durable);
    assert(gate_dec2::clearRepairedHistory(test,1796300020) && withCorrection.open(true));
    assert(withCorrection.pendingCount()==2 && withCorrection.correctionNonce()==1796300000);
    assert(withCorrection.snapshot() && !memcmp(&expect,withCorrection.snapshot(),sizeof(expect)));
    assert(parked==base.bytes);
}
