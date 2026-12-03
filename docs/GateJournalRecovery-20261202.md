# December 2 Gate journal evidence and recovery

Gate 192.168.3.30 last reported firmware 26.12.01.3, SD available, count recovery ready, flash CORRUPT_PRESERVED, archive FLASH_NOT_READY and zero reported free slots. Daily exits were 316 and season exits were 3,924. Official buckets in report order were 89, 113, 108, 0 and 5, totaling 315. Preserve all three measures separately. No recorded exit appears between 19:58:43 and 21:03:32. The available evidence does not establish how many vehicles passed during that interval.

Greg verified 19 downloaded production files in `C:\Users\greg\OneDrive\Documents\GateEvidence-20261202-213308-077`. The nested SD TrafficJournal listing timed out. Its contents remain unverified. The Gate web download handler reads SD files. Keep those originals and the internal flash evidence separately. The Car image-specific provisioning procedure does not apply. See [incident analysis](incident-2026-12-02-gate.md) and [overnight behavior](NightlyJournal.md).

## USB acquisition on the laptop

Use a quiet period when Gate can be taken offline. Photograph the current Gate status and record the local time before connecting USB. Close PlatformIO Serial Monitor. Confirm the physical Gate board and its COM port in Device Manager. USB bootloader entry interrupts counting, volatile state and telemetry. Allow serial auto-reset on the DevKit. The collector uses PlatformIO's Python and esptool v4, reads flash ID and reads the entire detected chip twice, keeping the application stopped after each operation. The tool never issues an erase or write command to the chip. If auto-reset or a read fails, retain the partial folder. Diagnose before retrying with a fresh folder.

Run in the Gate repository in PowerShell. Supply the confirmed Gate port at the prompt. The new evidence folder is deliberately outside the Git checkout and separate from the verified SD files. Full images can contain network credentials. Keep them private.

```powershell
$py = "$env:USERPROFILE\.platformio\penv\Scripts\python.exe"
$port = Read-Host 'Physical Gate USB COM port (for example COM7)'
$gateFlash = Join-Path "$env:LOCALAPPDATA\MSB-Recovery" ("GateFlash-" + (Get-Date -Format yyyyMMdd-HHmmss-fff))
& $py .\tools\gate_journal_evidence.py capture $port $gateFlash
if ($LASTEXITCODE -ne 0) { throw "Capture incomplete. Keep $gateFlash for review." }
& $py .\tools\gate_journal_evidence.py inspect "$gateFlash\gate-journal-working.bin" "$gateFlash\analysis"
if ($LASTEXITCODE -ne 0) { throw "Offline inspection incomplete. Keep $gateFlash." }
Get-Content "$gateFlash\manifest.json", "$gateFlash\analysis\report.json"
```

Capture checks byte equality, expected chip size, partition-table MD5, boundaries, OTA slots and the unencrypted spiffs data partition. Only a matching pair with an approved layout yields an original 1 MiB journal and a working copy. Capture deliberately leaves Gate in download mode. An ordinary reset starts installed firmware and its normal startup storage logic. Plan return to service explicitly after acquisition.

## Offline interpretation

The inspector does not mount flash or call JournalStore::open, which can perform startup recovery writes. It inventories both banks, saves every non-erased slot, and exports checksum-valid committed records in sequence order with their bank and slot, daily and season totals, all 24 hourly and 24 official buckets, and event metadata. Rows from invalid headers can be evidence of individual records only. Duplicate sequences, torn records, invalid checksums, out-of-order records, and overlapping sequence ranges require review. The full images retain partition headers, erase receipts, settings and other bytes outside the exported records.

Use report.json and records.csv to identify dated snapshots and compare their sequence, time, official-complete flag, buckets, daily and season counts with the verified SD CountState and close-of-show files. The last flash snapshot may predate SD-only passages. A zero bucket and a gap in records do not prove zero traffic. Preserve conflicts and both inputs. Do not choose a replacement baseline by taking the highest number or summing all snapshots. Physical recovery, any erase/format, or count correction requires a separate reviewed action and Greg's approval.

Host coverage includes two mocked serial reads of synthetic full flash with overlapping bank ranges and intact bucket and count snapshots, plus refusal of a damaged partition table. Production USB acquisition, Gate image analysis, ESP32 build and field checks remain pending. Candidate firmware 26.12.02.1 schedules overnight maintenance but does not repair this rejected journal.
