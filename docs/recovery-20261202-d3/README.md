# Gate exit reconstruction for December 2, 2026

The D3 gate camera shows 68 outbound vehicles missing from the Gate SD exit log between the recorded exits at 7:58:43 p.m. and 9:03:32 p.m. Central. Adding those passages to the 315 recorded official exits gives **383 official exits** and **3,992 season exits through December 2**. The season total through December 1 was 3,609. The Car Counter recorded 382 official entries on December 2. Entries and exits are independent observations.

| Official Gate bucket | Original | Added from D3 | Rebuilt |
|---|---:|---:|---:|
| 6 PM | 89 | 0 | 89 |
| 7 PM | 113 | 0 | 113 |
| 8 PM | 108 | 4 | 112 |
| 9 PM | 0 | 58 | 58 |
| After 9 PM | 5 | 6 | 11 |
| Official daily total | 315 | 68 | 383 |

The cumulative summary reads 89, 202, 314, 372 and 383. The original closed snapshot also carries a separate live daily count of 316. Applying the same 68 exits to that historical live count gives 384. The reporting copies use the official daily count of 383. These are historical December 2 figures. The running counter has its own current-day count and season baseline.

## Evidence

The 42 D3 clips cover 7:54:57 p.m. through 9:14:58 p.m. by the clock printed on the video. All clip boundaries inside the reported outage meet at the same or the next displayed second. Adjacent export batches repeat about one minute around 8:24 and 8:54. The last available frame precedes the requested 9:25 p.m. endpoint by 10 minutes and 2 seconds. The recordings cover the entire gap and extend beyond all five exits the Gate logged after it. Any additional exits after 9:14:58 p.m. remain unaudited by video.

The outbound lane was sampled three times per second at two positions along its direction of travel. Both lane strips were examined throughout the available video. Frames from individual crossings confirmed outbound travel and allowed cars at clip joins to be followed across both files. Volunteers walking, vehicles moving across the background and duplicate views of the same car were excluded. The evidence ledger contains 87 distinct outbound passages.

The first 14 passages matched original Gate exit numbers 297 through 310 in order. The final five matched original numbers 311 through 315. Each match was within two seconds of its recorded time. The intervening 68 vehicles appear in the rebuilt log as exits 311 through 378. The five surviving original rows keep their measured values and become exits 379 through 383 in the rebuilt copy.

The camera time is the displayed local time at the selected frame in the foreground exit lane. For new rows, the estimated Gate time is the camera time plus one second, the median difference across the 19 matches. Individual matched differences ranged from zero to two seconds. None of the new exits changes buckets anywhere in that observed range. The first newly observed vehicle appears at 7:58:53 p.m. and the last at 9:02:49 p.m. camera time. Missing beam durations, occupancy and inter-car timing are blank. For existing rows those fields preserve the Gate's original measurements, including the recorded occupancy after the outage.

- [Passage ledger](passages.csv) gives each camera time, exact clip name, playback offset, original ordinal where available, and rebuilt ordinal. Filter Evidence to D3_RECOVERED for the 68 additions.
- [Source manifest](video-manifest.csv) gives the exact filenames, byte counts, SHA-256 hashes and displayed start and end times. Source videos stay in the original archive.
- [Rebuilt file hashes](rebuilt-sha256.txt) identify the four offline CSV copies.
- [Offline rebuild tool](../../tools/rebuild_dec2_gate_video.py) checks all four input hashes against the verified December 3 morning download and writes a new directory. The original closed binary snapshot and device storage are separate evidence.

## Reproducing the CSV copies on the laptop

The delivered ZIP already contains the four rebuilt CSVs. To regenerate them, run the following from the Gate project with the existing case-folder variable pointing to the original evidence. Use a new output folder each time.

```powershell
$out = Join-Path $env:LOCALAPPDATA ('MSB-Recovery\Dec2-D3-' + (Get-Date -Format yyyyMMdd-HHmmss))
& $py .\tools\rebuild_dec2_gate_video.py (Join-Path $case 'SD\Gate') $out
```

These reporting copies end on December 2. Uploading them over active seasonal files would discard records added since the backup. Applying a correction to the live controller requires separate authorization and a current baseline. The documented video reconstruction makes no change to the controller, SD card, MQTT, settings or recovery checkpoints.

## Verify the uploaded file on Gate

The December 3 file manager screenshots showed `ExitLog.csv` at zero bytes and a “Failed to fetch” banner. The web page uses the same banner for upload and refresh errors. The installed upload handler removes an existing destination when a transfer begins and does not check how many bytes the SD write accepted. A fresh download of the live filename and a SHA-256 comparison establish its contents.

Use [gate_exitlog_check.py](../../tools/gate_exitlog_check.py) from the park laptop. Its default operation selects Gate's current-season directory and reads the live file. An explicit `--restore` checks first, finds the rebuilt CSV beside the script or in Downloads by its SHA-256, and uploads it under a unique temporary name. It verifies the returned bytes, rechecks the original, preserves an existing file under a spare name, promotes the staged file, and reads the live filename again. An unfamiliar live file stops replacement. Use this one-time installation before official traffic starts and keep the file manager in the season folder. A “VERIFIED” final readback confirms the 193,410-byte reconstruction. This operation addresses the exit CSV only.
