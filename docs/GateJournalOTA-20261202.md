# Gate raw journal capture over the park network

Greg works OTA and has no USB access tonight. Gate is needed again by 4:30 PM Central December 3. The installed web downloads and occupancy history read SD files. Gate requires a diagnostic application to expose the internal journal over Wi-Fi. The existing 19-file SD evidence set stays in its own folder. See [incident evidence and baseline](GateJournalRecovery-20261202.md).

## Build on the laptop

With the Gate review branch checked out and the usual private Wi-Fi credentials and licensed OTA library available, run these PowerShell commands in the Gate repository.

```powershell
$pio = "$env:USERPROFILE\.platformio\penv\Scripts\platformio.exe"
& $pio run -c platformio-gate-readback.ini -e gate-journal-readback
if ($LASTEXITCODE -ne 0) { throw 'Gate diagnostic build failed' }
Get-Item .\.pio\build\gate-journal-readback\firmware.bin
```

This builds the separate maintenance application. It uses the Gate Wi-Fi AP list, the existing partition guard, a fixed-length read-only journal endpoint and ElegantOTA firmware mode. The normal Gate source directory, beam capture, SD, journal initialization, count restoration, MQTT and reset scheduler are excluded from this application. It does not count. The regular Gate build still uses platformio.ini.

## Deployment decision

Record the current Gate identity, firmware, count values and storage status before an upload. Keep a previously working production Gate firmware binary ready for the return OTA. Firmware-mode OTA erases/writes the inactive application slot, updates boot selection and reboots. That changes flash outside the journal. The raw download covers only the 1 MiB journal, not the settings or a whole-chip backup. The diagnostic explicitly avoids saving Wi-Fi configuration and does not access count settings or SD. If this application fails to reconnect, USB may be needed to regain access. The network-only return path has not been field tested.

Obtain Greg's approval before the OTA flash write. Once approved, Greg can upload the diagnostic firmware.bin to Gate using the existing firmware updater. Check /identity for espGateCounter-journal-readback-1, and confirm /update is reachable. A reset alone restarts the diagnostic. Returning to counting requires a separate approved production firmware OTA and startup verification.

## Capture and inspect

After the diagnostic is running, execute from the Gate repository:

```powershell
$py = "$env:USERPROFILE\.platformio\penv\Scripts\python.exe"
$gateFlash = Join-Path "$env:LOCALAPPDATA\MSB-Recovery" ("GateJournalOTA-" + (Get-Date -Format yyyyMMdd-HHmmss-fff))
& $py .\tools\capture_gate_journal_ota.py $gateFlash
if ($LASTEXITCODE -ne 0) { throw "Capture incomplete. Preserve $gateFlash." }
Get-Content "$gateFlash\manifest.json", "$gateFlash\analysis\report.json"
```

Use the reports and records.csv to reconcile preserved snapshots against the December 2 SD evidence before choosing a repair or trusting a baseline. Capture alone does not restore journal health. No journal erase, format or count correction is authorized. The overnight production candidate cannot repair an existing rejected journal on its own.

## Operator build evidence, December 2

Greg's laptop built gate-journal-readback from 75e602f with ElegantOTAPro 3.1.4 and ESPAsyncWebServer 3.6.0. PlatformIO reported SUCCESS in 119.78 seconds, 43,792 bytes RAM and 781,365 bytes program flash. The output image was .pio/build/gate-journal-readback/firmware.bin. This transcript confirms compilation only. Diagnostic installation, remote return to production and flash-journal acquisition remain unverified.
