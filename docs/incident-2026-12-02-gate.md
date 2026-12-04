# December 2 Gate counting outage

Installed Gate build 26.12.01.3. The last observed pre-gap heartbeat reported 305 exits and the SD log continued through 310 at 19:58:43. Exit 311 arrived at 21:03:32. The 20:00 hourly bucket contains zero. The collection status showed SD available and flash journal corrupt before the later SD-offline screenshot.

## Foreground storage regression

Compare December 2025 commit 4b18fe2 with the journal integration ebcc7d3 and scheduler d30e9d3. In src/main.cpp the foreground loop services both beam detection and MQTT. In src/services/TrafficJournal.cpp, serviceTrafficJournal starts bank reclamation below 812 available slots. In include/traffic/JournalStore.h, reclaim opens and verifies the archived copy of each committed victim record via SdJournalArchive before returning. One bank holds 1,625 records. The 100 ms service interval limits invocation frequency only. Failure partway can repeat earlier work at a subsequent invocation.

The field reading was 814 free slots. The last heartbeat and log show five more exits. If each consumed a slot and archiving was caught up, the threshold fell inside those five exits. Health topics are asynchronous. There is no trace of which function actually held the processor during the gap.

## Host reproduction against the installed journal implementation

Using the Flash, Archive and counts fixtures in tests/journal_store_test.cpp, start with empty flash and append one valid vehicle snapshot per iteration. Archive each appended record and invoke reclaim on eligible banks under the production threshold. The first three reclaim calls that freed space processed 1,625, 814 and 1,625 records at append sequences 2,439, 4,064 and 4,878. These are synthetic journal sequences, independent of the field exit numbers.

In a second run defer maintenance at append 4,064, accept append 4,065, then reopen the same flash bytes before another reclamation. open(true) returns false with JournalHealth::Corrupt. append prefers space in bank zero and subsequently returns to a partially used bank one, producing overlapping sequence ranges. Startup explicitly rejects overlapping ranges. No damaged media or injected byte corruption is needed for this result. The Gate flash image and reset cause are unavailable, so the reproduction does not identify which startup check failed on the installed device.

Car has the same foreground reclamation on the direct-occupancy branch. Its field maximum beam-drain interval was 488,977 ms. That measurement alone cannot attribute an entrance count loss.

## Repair acceptance

Keep archive verification bounded across loop iterations and avoid bulk storage work while counting. Maintain a single contiguous sequence range per bank under delayed or failed archive service. Preserve existing field data during recovery. Exercise repeated rotations with an archive backlog, slow and failed SD reads, reboots between appends and maintenance, and simultaneous passages and heartbeats. Confirm on ESP32 with season-sized storage before release.

## December 3 SD collection at 09:29 local

Gate ExitLog, nightly bucket and cumulative CSVs, and the dated closing snapshot agree on 315 official exits in buckets 89, 113, 108, 0, 5. Closing snapshot daily 316, season 3,924, official-complete true. Car recorded 382 official entries. The 67 difference does not establish the number or hour of missing exits. Gate USB capture and journal analysis are pending. Operator evidence folder: `CounterRecovery-Dec2-20261203-092933`.

## Gate flash readback and offline inspection, December 3

Greg captured two matching 4 MiB reads on COM7. Whole-chip SHA-256: 03cfd94fadf961e0773eb81115bc727018ef7a7c46634321726a3783981ff3d5. Extracted journal and inspected working-copy SHA-256: f9476d83eaac69913be54e4eeada7703c6a0159f3946ff1e7367c55e04adf7c7. Both headers passed. Bank 0 contains 1,625 valid records spanning 2440–4064. Bank 1 contains 816 valid records spanning 1626–4066 with 809 erased slots. Neither bank had torn, invalid, or internally out-of-order records. No duplicate sequences. The combined 2,441 unique sequences fill 1626–4066 exactly. This field image exhibits the overlapping bank ranges rejected by the startup check. It does not establish how many exits were missed or the cause of the gap in real time. Physical repair is pending. Verify normal firmware open and replay using a copy and reconcile the newest snapshot against SD before proposing any device write.


## Offline replay of the captured Gate journal

The supplied journal matched the COM7 SHA-256. Candidate 583a993 JournalStore::open rejected the original layout as Corrupt. In RAM, sorting the 2,441 original record bodies into distinct bank ranges with valid bank headers and empty receipt areas allowed open and replay to pass without any store writes. Replay compared all 320 bytes per record against the original and checked consecutive sequence IDs 1626–4066. The last flash snapshot is December 2 at 19:58:43, daily 310 and season 3,919. The later SD closing snapshot is daily 316, official 315 and season 3,924. A reordered journal alone is stale as a recovery baseline. No live repair or correction performed. For future laptop evidence use `$env:LOCALAPPDATA\MSB-Recovery`; the operator does not use OneDrive.

## December 3 offline checkpoint reconciliation

The post-reboot screen showed build 26.12.01.3, SD available, recovery ready, beam capture OK, zero capture drops, daily 0 and season 3,924. On a host-only copy of the reordered journal, the candidate firmware append routine accepted two snapshot events (kind 3) containing the original 224-byte ClosedCounts-20261202.bin and CountState.b records, in count sequence order 5018 then 5019. CountState.a matched the closing file exactly. The firmware reopened the result, replayed sequences 1626–4068, retained all 2,441 original records byte-for-byte and restored the full December 3 snapshot byte-for-byte. The host image had 807 available slots, daily 0 and season 3,924. These two new journal records represent existing SD checkpoints, not new passages. This is an offline test. Before a live journal-only replacement, recheck the live journal identity, latest count-state files and conflicting archived sequence IDs 4067 and 4068; retain any newer evidence and obtain operator approval. No repair has been deployed.

## Production candidate 26.12.03.1

Gate measures exits for traffic analysis and flow messages. The normal PlatformIO environment includes the overnight rotation fix and now uses the 15-character production pending namespace traffic-prdpend. The old production name had 16 characters and could not open on ESP32. The test-session namespace is unchanged. A good SD restore preserves an independently reported flash fault.

The operator builds and flashes. This candidate alone cannot repair the two existing crossed bank ranges. The local preparation tool tools/prepare_dec2_gate_repair.py accepts the original evidence case folder and only produces the tested repair bytes under LOCALAPPDATA/MSB-Recovery. It validates the original journal and both dated count states by SHA-256. The optional --check-live checks Gate's current count status and both SD slots, the December 2 closing file, and the two prospective archive identities without listing TrafficJournal. A live check expires if counts or files change. Immediately before a separately approved write, freeze Gate, confirm its journal data and actual partition offset again, and retain the original backup. A USB application upload may write boot/partition/OTA metadata; use the existing firmware-only update process for a normal application update.

The repaired data contains 2,441 original records and two snapshot records. Expected image SHA-256 is d9a8aa88c43713b73155b2bde7a0438b8df42d088df43ea1ed2f8a6064346c0c. Physical installation, post-repair counts and beam acceptance are outstanding. December 2's unobserved exits remain an independent traffic-analysis question.

Greg reported a successful normal Gate ESP32 build on December 3 in 78.80 seconds using esptool 4.5.1. PlatformIO generated `.pio/build/az-delivery-devkit-v4/firmware.bin`. This confirms the local build step. Deployment, live journal preflight and on-device repair are separate steps.

## Operator preflight before any live write

December 3 10:23:27 local heartbeat: installed 26.12.01.3, boot 10:20:28, daily exits 0, production READY, SD health OK, settings OK_RESTORED, hourly export OK, RTC OK, beam drops 0, maximum beam drain interval 3437 ms. Journal CORRUPT_PRESERVED, archive FLASH_NOT_READY, count persistence SD_ONLY_FLASH_FAULT, pending-count health SAVE_FAILED_FLASH_AND_NVS, unassigned recovery count 0. DHT subsequently sampled 52.88 F. The Calendar/Summary payload is dated November 4 and is not evidence for December 2. Operator reported that both live count slots and the Dec 2 closing file matched, archive identities 4067/4068 were reported absent, and laptop preparation yielded SHA-256 d9a8aa88c43713b73155b2bde7a0438b8df42d088df43ea1ed2f8a6064346c0c. Captured table places spiffs at 0x290000, size 0x160000; only its first 0x100000 bytes comprise the journal. Fresh frozen-source identity and post-write readback remain necessary for a separately approved journal repair. Live repair and production deployment remain pending.

## Installed 26.12.03.1, before journal repair

Greg reported Gate boot 2026-12-03 10:26:28 local and MQTT heartbeat at 10:26:57 with exit 0. The serial boot log contained neither KEY_TOO_LONG nor a transient count-persistence OK. MQTT pendingCountHealth was OK with zero unassigned events. Count persistence remained SD_ONLY_FLASH_FAULT, journal CORRUPT_PRESERVED, archive FLASH_NOT_READY, free records 0. Production READY, SD OK, settings restored, beam capture OK with zero drops. DHT later reported 52.9 F, 70.7% RH on serial. The season total was not visible in this post-update capture; confirm current SD baseline before replacing journal bytes. Journal repair and post-repair acceptance remain pending.

## Gate journal repaired in the field, December 3

The operator received GATE REPAIR VERIFIED after the guarded COM7 repair. The tool emits this result only after a full-chip comparison against the original with the approved 1 MiB journal substituted, a restart and a live status check. Gate reported firmware 26.12.03.1, /GC/2026, journal OK, 807 free records, SD available, counts ready, beam capture OK, zero capture drops, daily exits 0 and season exits 3,924. The recovered journal retains the December 2 counts and buckets documented above. Archive status was NOT_ATTEMPTED at this first check. The next overnight archive and subsequent field passages are separate from the verified repair. The missing December 2 exit timestamps remain unresolved. No entrance or exit counts were corrected.

## December 3 daytime passage check

Greg made three test passages at Gate. Before the test, the file manager showed 0 daily exits, 3,924 season exits and 807 free journal records. At 11:10 local, the heartbeat showed 3 exits and the journal reported 804 free records. Count persistence, pending counts, flash journal, SD and beam capture all reported OK. Beam capture reported zero drops. The post-test MQTT excerpt did not include the season total.

The red SD archive tile in 26.12.03.1 displayed DEFERRED_UNTIL_MIDNIGHT, the expected daytime state. The file manager candidate 26.12.03.2 uses a neutral tile for that status. Overnight copying and reclamation still require field verification.

## Authorized December 3 pre-show archive

804 free records is the actual capacity after the three tests. The repaired journal began with 2,443 retained records. Greg authorized a one-time verified archive before 4:30 PM local. On normal application upload of Gate 26.12.03.2 the existing archive worker can run on the identified physical Gate on December 3, 2026, during the daytime before 16:30 and outside official show time. It uses the same SD readback and bank-retirement checks as the overnight worker. The exception expires when the banks containing the repaired sequence range retire or the time window closes. No clock adjustment or count correction is part of this operation.

Use the normal Gate project and application update. Check the live daily and season counts before and after. Completion in a quiet interval is journal OK, SD available, the same count baseline, and 3,249 free slots out of 3,250. The remaining record is the recovery checkpoint. A steady slot count during copying or verification is expected. If SD readback or verification fails, preserve the reported state. Field completion is pending.

Host validation used a read-only copy of the Gate repair image and three simulated daytime exits. At 804 free slots the worker verified 2,446 original and simulated records in the mock archive and archived the new checkpoint. Reopening the resulting copy retained daily 3, season 3,924, pending count and correction nonce, with 3,249 usable slots. A conflicting SD record blocked the first copy and preserved the flash bytes. The physical SD is verified by the device during the authorized run.

Greg’s first field status after installing Gate 26.12.03.2 showed journal OK, archive ARCHIVING_BEFORE_SHOW, 804 free records, daily exits 3 and season exits 3,924. This confirms the daytime worker started on the installed Gate. Verified bank retirement and the final free-slot count are pending.

## Monitoring the catch-up from the park network

At 11:39:01 AM Central on December 3, Gate reported ARCHIVING_BEFORE_SHOW, journal OK, 803 free slots, daily exits 4 and season exits 3,924. A volunteer exited during the catch-up. The file manager showed SD available, count recovery ready and zero capture drops. The extra passage accounts for the change from 804 to 803 free slots. The time and readings alone do not establish the copying rate.

The installed firmware exposes the last SD-verified sequence at `GET /occupancyJournal` in the `last` field. With no range parameters this reads the sequence from RAM. During ARCHIVING_BEFORE_SHOW an increase between readings shows forward progress, including when an existing SD record matched the flash record byte for byte. During VERIFYING_ARCHIVE the worker independently checks a bank before freeing it. The last sequence can hold steady through that phase. The file manager reports free space once the whole bank retires, and 26.12.03.2 does not expose a per-slot verification cursor.

Read-only PowerShell check from the park laptop:

```powershell
(Invoke-RestMethod 'http://192.168.3.30/occupancyJournal' -TimeoutSec 10).last
```

On December 3 from 12:06:41 PM through 12:12:12 PM Central, 12 consecutive field readings showed ARCHIVING_BEFORE_SHOW. The last verified sequence rose from 2,395 to 2,483, advancing eight records per interval. That is 88 records in 331 seconds, or 15.95 records per minute during the initial archive pass. All readings showed 802 free slots, 5 live daily exits and 3,924 season exits. At 12:12:12, 858 records from the repaired range beginning at 1,626 had been verified. Bank verification and reclaimed capacity were still pending; this sample measures only the initial pass.

## December 2 rollover replay and full-capacity qualification

The recovered Gate flash contained valid records with overlapping sequence ranges across its two banks. To test the exact ordering, the host fixture appends through 2,439, archives the records, retires bank 0, then continues through 4,066 with maintenance paused. It reopens copies at 4,064, 4,065 and 4,066. With the 26.12.01.3 journal sources (Gate d231a0d and Car ccca59e) the copy at 4,065 reports Corrupt. Both 26.12.03.2 journal sources (Gate 5d8d49f and Car 5684803) reopen all three copies and reconstruct every synthetic snapshot from flash and the archive, including hourly and official buckets, daily counts and a distinct season total. The append path writes to the newest bank and switches only to an unused bank. This verifies the specific rollover fix. The cause and exact number of the unobserved December 2 passages remain undetermined.

A separate host scenario found a full-capacity fault in 26.12.03.2 on both counters. After 3,250 durable records and one refused append, the overnight worker copied and verified the 3,250 records on mock SD. It then reported FLASH_NOT_READY with zero free slots because its health check also blocked retirement of a full, readable journal. Neither field status cited above showed a full journal.

The 26.12.03.3 candidate lets a full journal use the normal verified retirement path during the existing authorized window. A mismatched SD record still blocks erasure, and a flash read failure still stops the worker. The regression requires reclamation without reboot, 3,249 slots free with one recovery checkpoint, the correct dated counters after reopening and a subsequent successful append. A separate 20-cycle test checks repeated bank reuse with 25,000 simulated passages, one checkpoint per cycle, and a reopen between bursts. These are host tests. Operation on the park SD cards, the duration of the maintenance window under field load, and 26.12.03.3 installation require separate confirmation.

A flash record per passage cannot be guaranteed when the journal has no space. Count checkpoints, resets and corrections also consume records. The pre-show checks are journal health, free records and the last completed archive. A report of DEFERRED_UNTIL_MIDNIGHT says when the worker can run again. A quiet fully reclaimed journal holds one checkpoint and reports 3,249 free records.

## December 3 catch-up at 2:22 p.m. Central

Greg's Gate monitor on December 3 showed `ARCHIVING_BEFORE_SHOW` advancing from sequence 3,934 at 2:12:45 p.m. to 4,026 at 2:22:18 p.m. Free journal capacity stayed at 798, live daily exits at 9, and season exits at 3,924. The installed Gate version last confirmed for this run was 26.12.03.2. These readings establish continued progress during the first archive pass.

The 92 records in 573 seconds give about 9.6 records per minute. At that rate the 42 sequences remaining to the repaired image's endpoint of 4,068 would take about four and a half minutes. The first pass also includes newer records. A separate readback of each eligible bank's archived records must succeed before its flash space becomes available. The installed status exposes the first pass's verified sequence and does not expose the slot-by-slot readback position. The first-pass rate therefore cannot establish a completion time for reclamation.

In Gate source `5d8d49f` the December 3 exception permits starting another maintenance step only before 4:30 p.m. Gate RTC time and while outside the official show window. A step already in progress can finish. Retiring the repaired backlog ends the exception early. If the deadline arrives first, routine maintenance becomes eligible again at midnight. The final observation at 2:22:18 p.m. does not confirm either bank retirement or completion.

## D3 video reconstruction of December 2 exits

The Gate camera shows 68 missing exits between the original exits at 7:58:43 p.m. and 9:03:32 p.m. Central. The reconstructed official buckets are 89, 113, 112, 58 and 11. They total 383 on December 2 and bring the season through that date to 3,992. The original SD reports and live controller are separate from these reconstructed copies. The [D3 reconstruction](recovery-20261202-d3/README.md) contains the per-vehicle evidence, coverage limits, source hashes and reproduction instructions.

## December 3 Gate verification at 2:45 p.m. Central

From 2:38:11 through 2:45:43 p.m., all sixteen polls reported `VERIFYING_ARCHIVE`, archived-through sequence 4,078, 797 free journal records, 10 live daily exits and 3,924 season exits. The earlier 2:22:18 p.m. sample was in the copy phase at 4,026. On the last confirmed installed Gate build, 26.12.03.2, the sequence advances when an archive copy verifies. Before retiring a bank, the firmware checks each committed slot against its SD file using a separate in-memory cursor. The status reports the result of the last step. The monitor exposes neither that cursor nor the time of the last step. The readings establish entry into verification and do not establish how many slots advanced during these 7 minutes 32 seconds. Bank retirement is still unconfirmed.

A fresh Gate download named `ExitLog (7).csv` was byte-for-byte identical to the original input used for the D3 reconstruction. It contained 191,098 bytes with SHA-256 `c7f91d1f5782ca969621cf5f0be782b98d66ba05cda170c281b167267f6c0c93`, 3,924 passage rows across the season and 315 on December 2. The final row was December 2 at 9:13:59 p.m. In production, this Gate firmware increments the live daily counter for qualified off-hours exits and appends to the seasonal exit CSV only within the official window. This comparison verifies the exit-log baseline only. The 68 D3 additions remain in the offline reconstruction.

## Rebuilt exit log verified on Gate SD

On December 3 Greg ran the staged restore from the park laptop. The initial readback of `/GC/2026/ExitLog.csv` returned zero bytes. The helper verified the temporary copy, preserved the empty file as `Dec2-saved-7642383eaafb.csv`, and read back the final `ExitLog.csv` from Gate. It contained 193,410 bytes with SHA-256 `c12055346b29f04ccc03da8b1143966c563f03f20c525332216d331869609f84`, matching the reconstructed file exactly. This confirms installation of all 68 camera-recovered rows, bringing the December 2 log to 383 exits and the season log through that date to 3,992 rows. The operation applied only to the exit CSV. Historical summary files, closed-count checkpoints and the live season counter require separate reconciliation. Journal reclamation status was not part of this readback.

## Authorized Gate reports and season correction

After the 193,410-byte exit-log readback, Greg authorized reconciling the December 2 Gate reports and carrying 68 recovered exits into the live Gate season baseline while preserving December 3 counts. The [laptop helper](../tools/gate_dec2_totals.py) uses the installed Gate application's existing SD and MQTT interfaces. Use `--apply` for the authorized operation. Running without that flag performs the preflight. The application and the Car Counter require no changes.

The helper expects the exact D3 exit log, the original closed-day evidence, healthy Gate flash and SD, and a verified December 3 checkpoint with no official passages yet. This invocation runs before the requested 4:30 p.m. Central deadline on December 3. It reads the three live CSV files, updates only the December 2 counts, and saves the original bytes in the laptop's LocalAppData/MSB-Recovery folder. A separately named SD file for each report must read back correctly before any replacement begins. Old active files move to spare names. A retry recognizes corrected rows and can resume an interrupted promotion. Each final CSV is re-read and compared in full, including any December 3 row. The original `ClosedCounts-20261202.bin` remains evidence. Gate restores current counts from its journal and alternating current-day checkpoints.

For the live season, Gate accepts a timestamped, non-retained `show,3992` command on `msb/traffic/GateCounter/Config/countCorrection`. The installed callback writes an absolute season total and a replay identifier in one flash commit while preserving the current daily count, reset date and hourly arrays. The helper can publish through the park Home Assistant using an existing HA_TOKEN or HASS_TOKEN. Otherwise it displays the topic and a fresh payload for the operator's connected MQTT Explorer session. Acceptance expires after 60 seconds on the Gate clock. A completed correction is recognized on rerun. The final check requires 3,992 in live status, the newest valid current-day SD checkpoint and SHOWTOT.txt. Off-hours passages can legitimately raise the live daily count during the operation. The helper checks their original baseline and official buckets and writes a local verified.json receipt only after the final report and count readbacks.

All three report transforms matched the verified offline reconstruction using the captured originals. An appended December 3 hourly row survived byte-for-byte. Eight host tests exercised replay, interrupted promotion, concurrent file changes, an off-hours passage, bad checkpoints and the two publish paths. A separate host run of installed Gate source 5d8d49f applied the actual operating-service correction callback at December 3 15:00 Central with 10 daily exits and season 3,924. It retained the raw and official hourly arrays, accepted another off-hours exit, rejected the consumed timestamp on replay and reopened with daily 11 and season 3,992. **Live application and the operator's final verification line are pending.**

## December 3 field check at 3:23 p.m. Central

The operator's Gate SD readback verified the rebuilt ExitLog.csv at 193,410 bytes with SHA-256 c12055346b29f04ccc03da8b1143966c563f03f20c525332216d331869609f84. The report helper reached its MQTT prompt after comparing all three installed CSVs with the reconstructed files. The December 2 official buckets were 89, 113, 112, 58 and 11, totaling 383 exits. The corrected December 2 season figure in the reports was 3,992.

On Gate firmware 26.12.03.2, both /storageStatus and the downloaded SHOWTOT.txt still read 3,924 after the operator published the complete timestamped season correction. The cause of the unsuccessful correction remains undetermined. At 15:23:56 Gate's heartbeat showed 10 daily exits. MQTT reported count persistence, pending count health, RTC, flash journal and beam capture OK, zero dropped beam edges, 797 free journal records and ARCHIVING_BEFORE_SHOW. The season correction remains outstanding. The current-day baseline and the historical closed checkpoint must be preserved. A normal Gate application OTA restores the existing count state. The replacement firmware does not import the corrected season from the CSV reports.

## Gate-only discard authorized after the 3:25 p.m. reboot

The 26.12.03.5-review boot restored 10 live daily exits and 3,924 season exits, with 797 free slots, SD and flash healthy, and zero dropped beam edges reported. Daytime verification restarted under the existing December 3 exception. Greg withdrew that exception and explicitly authorized discarding the old internal journal events. The reconstructed December 2 log and CSV reports had already passed readback. Changing the live season total to 3,992 is a separate authorized operation with its own confirmation.

Gate 26.12.03.6-review removes the daytime catch-up call. Before 4:30 p.m. Central on December 3, a normal application OTA on the identified Gate can release the old flash banks at boot. The hardware clock, factory MAC, field record fingerprints, current-day complete checkpoint and absence of official December 3 counts bound the operation. The boot routine commits an erase receipt in the surviving bank, keeps the latest count snapshot and replay state there, and moves that snapshot to a fresh bank before retiring the second bank. It uses the journal partition and leaves the SD card alone. A reboot resumes a committed erase; the original sequence boundary prevents repeating a completed discard. With no new passages, expected free slots are 3,249 of 3,250. The surviving checkpoint accounts for the remaining slot.

The device takes additional time during this one boot for two bank erases and their readbacks. Greg chooses the OTA interval. Inspect /storageStatus afterwards for firmware, countsReady, journalHealth, journalFreeRecords, daily, show and beamCaptureDropped. A new passage can increase the live daily count and consume a slot. Gate installation, actual boot duration and on-device readback of the discard remain to be confirmed.

At 4:03:46 p.m. Central on December 3 the installed Gate booted 26.12.03.6-review. Its 4:03:52 MQTT report confirmed 3,249 free slots, journal health OK, ten daily exits and zero reported capture drops. SD health reported OK, while the archive reported SD_OFFLINE_FLASH_ONLY and count persistence reported OK_FLASH_SD_PENDING. This first sample leaves the current SD checkpoint unconfirmed. The Gate heartbeat did not include the season total. The prior live readback was 3,924. The retained correction payload alone does not confirm 3,992.

## December 4 field readback and dashboard terminology

Greg's December 4 morning file managers showed Car at 4,420 official season entries and Gate at 4,386 season exits. Daily entries and exits had both reset to zero. Gate had 3,249 free flash slots. The authoritative show attendance comes from Car. Gate's historical `Cars/ShowTotal`, `/storageStatus` field `show` and CSV column `ShowTotal` carry its own season exits inside the Gate counting window. The Gate file manager and report viewer use the label **Season exits**. The wire and on-card fields retain their names for existing consumers.

December 3 began at 3,960 live entries and 3,924 live exits. The increases to the December 4 readings are 460 and 462. At 9:06 p.m. the live dashboard had shown 460 entries and 460 exits. The final two-exit difference cannot be assigned to particular passages from these readings alone. December 2 video recovered 68 missed exits. The rebuilt log was verified, but the Gate's attempted season correction to 3,992 was never confirmed. Adding those 68 to the December 4 Gate baseline gives a reconciled estimate of 4,454 season exits, 34 more than official entries, assuming no intervening manual adjustment. This is a reconciliation calculation. No new correction is authorized or applied by this release.

## December 4 production SD review and Gate season correction

Greg authorized a single correction of the Gate season exits after reviewing the current SD files. The laptop read the production card before any correction. The whole-card collector timed out listing /GC/2026/TrafficJournal. All 29 selected production and root recovery files in Gate-count-review-20261204-111044-301.zip matched their manifest lengths and SHA-256 digests. ZIP SHA-256 was 92edd2f871ba67c0ad064f7bda98c6e941a80aa958a46eb6869da48ea609fd21. Both status captures identified espGateCounter on 26.12.03.6-review with a healthy journal, SD available, zero daily and 4,386 season exits.

| Local show night | Official exit buckets | Official exits | Correct cumulative exits |
|---|---|---:|---:|
| December 1 close | 81, 124, 101, 53, 7 | 366 | 3,609 |
| December 2 | 89, 113, 112, 58, 11 | 383 | 3,992 |
| December 3 | 115, 172, 114, 55, 6 | 462 | 4,454 |

The 215,363-byte ExitLog.csv (SHA-256 82a655aa48001e5c405622bca7da3e5163165b7f2836b02ddebae73dd0336657) begins with the verified 193,410-byte rebuild. Its final two December 3 passages were at 21:14:43 and 21:18:54. The December 2 summary CSVs already show 3,992. The next night's CSVs and closed binary report 4,386, equal to the original uncorrected 3,924 plus 462. The December 4 SD checkpoint and SHOWTOT.txt also show 4,386. The December 2 closed binary is original evidence of the earlier 315 official exits. These historical files remain as captured. Car season attendance is a separate measure.

### Apply the verified live baseline

The operator builds and flashes Gate 26.12.04.2-review from review/sd-fallback-clean-night using the ordinary firmware-only upload. Before 16:30 park time on December 4, the boot routine checks the production card, both verified close records, flash and SD count state, today's official hours and current season export. At the expected baseline it commits 4,454 through the existing journal correction path. A fixed nonce prevents replay. Boot readback covers today's SD checkpoint and SHOWTOT.txt. New pre-show patrol counts are preserved. There is no background correction, historical file rewrite or journal erase. After the window this build performs no correction.

Verify on the park laptop:

```powershell
Invoke-RestMethod 'http://192.168.3.30/storageStatus' | Select-Object firmware,dec4SeasonCorrection,daily,show,countsReady,journalHealth
```

Success is dec4SeasonCorrection VERIFIED and show 4454 before the next official passage. Any other repair status needs inspection. Do not submit the December 3 absolute MQTT value. Host rehearsal uses copies of the December 2 and 3 closed snapshots and December 4 checkpoint and covers reboot, interrupted text export, patrols and guard failures. On December 4 Greg confirmed Gate was running 26.12.04.2-review. The refreshed file manager showed 4,454 season exits and 2 daily exits, count recovery ready, SD available, flash journal OK, maintenance idle, 3,246 free records and zero beam capture drops. The initial “Failed to fetch” banner cleared on refresh. The screenshot confirms the live total. The separate dec4SeasonCorrection field in /storageStatus confirms the on-device checkpoint and SHOWTOT.txt readback when it reports VERIFIED.

The [current-season SD backup for both counters](https://github.com/Gregovate/MSB-Show-Controls/blob/review/counter-sd-backups/docs/counter-sd-backup.md) keeps the large passage logs and both nightly reports off the controller.
