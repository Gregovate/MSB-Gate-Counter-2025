#pragma once
#include "JournalStore.h"

namespace gate_dec2 {
// This is a one-time, operator-authorized discard on the repaired Gate. It
// runs before the production journal opens, so no newer writer can race it.
// The normal boot reader already knows how to finish this two-bank operation
// after a power cut. Keep the full current snapshot and both replay counters.
template<class Flash>
bool discardBank(Flash& flash, traffic::JournalStore<Flash>& journal, unsigned victim) {
    using namespace traffic;
    const JournalRecord* keep = journal.latest();
    const CountRecord* counts = journal.snapshot();
    const uint32_t last = journal.bankLastSequence(victim);
    if (!last || !keep || !counts || last >= keep->sequence ||
        journal.bankLastSequence(1 - victim) != keep->sequence ||
        !validCountRecord(keep->counts) || memcmp(counts, &keep->counts, sizeof(*counts)) ||
        keep->schema != 2 || keep->reserved != journal.pendingCount() ||
        keep->event.correctionEpoch != journal.correctionNonce()) return false;

    // The receipt identifies an obsolete bank generation and the surviving
    // durable counts. For this specifically authorized discard no SD archive
    // is required. Never fabricate an archive readback or move its watermark.
    ReclaimReceipt receipt{};
    receipt.magic = 0x4d534252U;
    receipt.victim = victim;
    receipt.victimLast = last;
    receipt.keepLast = keep->sequence;
    receipt.keepCount = counts->sequence;
    receipt.checksum = journalHash(&receipt, offsetof(ReclaimReceipt, checksum));
    receipt.commit = journalCommit;
    const uint32_t base = (1 - victim) * journalBankBytes;
    for (uint32_t offset = 64; offset + sizeof(receipt) <= journalHeaderBytes; offset += sizeof(receipt)) {
        ReclaimReceipt check{};
        const uint32_t at = base + offset;
        if (!flash.read(at, &check, sizeof(check))) return false;
        if (!journalErased(&check, sizeof(check))) continue;
        const size_t commitAt = offsetof(ReclaimReceipt, commit);
        if (!flash.write(at, &receipt, commitAt) ||
            !flash.write(at + commitAt, &receipt.commit, sizeof(receipt.commit)) ||
            !flash.read(at, &check, sizeof(check)) || memcmp(&check, &receipt, sizeof(receipt))) return false;
        // open() verifies the surviving generation, erases only the authorized
        // victim, checks every erased byte and reloads the surviving snapshot.
        return journal.open(true) && journal.bankLastSequence(victim) == 0;
    }
    return false;
}

template<class Flash>
bool clearRepairedHistory(Flash& flash, uint32_t epoch) {
    using namespace traffic;
    JournalStore<Flash> journal(flash);
    if (!journal.open(true)) return false;
    const auto oldest = journal.oldestRetainedSequence();
    if (oldest != 1626 && oldest != 3251) return true;
    const auto* baseline = journal.snapshot();
    if (!baseline || baseline->date != 20261203 || !baseline->officialComplete ||
        journal.sequence() < 4068) return false;
    for (auto value : baseline->official) if (value != 0) return false;
    // Match two intact records from the exact reconciled field image, even
    // when the first bank was already retired by a previous boot.
    JournalRecord marker{};
    if (!journal.readAfter(3250, marker) || marker.sequence != 3251 || marker.checksum != 0xdf3a1317U ||
        !journal.readAfter(4067, marker) || marker.sequence != 4068 || marker.checksum != 0xdc67bb64U) return false;
    const CountRecord before = *baseline;
    const auto pending = journal.pendingCount(), nonce = journal.correctionNonce();
    if (oldest == 1626) {
        if (journal.bankLastSequence(0) != 3250 || !discardBank(flash, journal, 0)) return false;
    }
    if (!journal.bankLastSequence(0)) {
        if (!journal.stageNightlyCheckpoint(epoch, 0)) return false;
    }
    if (!discardBank(flash, journal, 1)) return false;
    return journal.snapshot() && !memcmp(&before, journal.snapshot(), sizeof(before)) &&
           pending == journal.pendingCount() && nonce == journal.correctionNonce();
}
}
