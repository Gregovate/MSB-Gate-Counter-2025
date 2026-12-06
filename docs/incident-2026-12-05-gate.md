# December 5 Gate reporting incident

All times are park local. Gate was running `26.12.04.2-review`. The last Gate heartbeat shown in MQTT Explorer carried 13:00:43 and three exits. Its retained online announcement was dated December 4.

| Time on December 5 | Source | Observation |
| --- | --- | --- |
| 18:07:44 | Direct HTTP replies | Gate 236 daily exits and 5,414 season exits. Car 374 daily entries and 5,515 season entries. |
| 18:09:11 and 18:09:15 | Gate HTTP | 243 daily exits and 5,421 season exits. Count recovery ready, zero reported capture drops. |
| About 18:10:56 | Home Assistant audit recording | 391 entries, three displayed exits, 388 estimated in park. The counter alert said to check Gate's heartbeat. |
| About 18:13:19 | Second audit recording | The entrance count advanced from 398 to 399. Gate stayed at three displayed exits. The estimate reached 396. |
| Following the recordings | Gate file manager | 269 daily exits and 5,447 season exits, 2,971 free journal records, zero reported capture drops and idle journal maintenance. |
| 18:17:20–18:17:29 | Gate restart and MQTT | The new boot heartbeat reported 283 exits. MQTT showed 283 daily exits and 5,461 season exits, both 14 above the prior file-manager reading. Count persistence was OK. The initial heartbeat had no entrance stamp and a null occupancy. The separately published InParkCars topic showed 138. |
| About 18:19:12–18:20:14 | Post-restart audit recording | Five vehicles passed the exit camera. The Gate beam indicators changed with each passage and cleared as the exit count rose from 291 to 296 in five separate increments. Entries rose from 429 to 434. The displayed balance was 138 at both ends. The Gate sample time advanced from 18:18:48 to 18:19:48. |

The direct Gate daily and season totals both advanced by 33 between the first reading and the file-manager capture. Home Assistant still displayed a much older exit count in both recordings. Its audit card subtracted that value from current entries even after its validated occupancy became unavailable. The captain reported a Gate failure. Home Assistant's notification concerned loss of occupancy, while the device-specific heartbeat warning appeared on the dashboard.

The storage page reports local state. The beam health indicator reports capture initialization and queue drops. Neither verifies delivery to Home Assistant or counts physical vehicles independently. The post-restart recording confirms that Gate reported five observed passages to Home Assistant. Greg estimated more than 150 cars physically in the park around this time. That estimate and the computed balance of 138 do not establish an exact occupancy or a count correction. The cause of the reporting interruption and the number of any missed physical exits earlier in the evening remain unresolved.

During a recurrence, record the park time, the latest Gate heartbeat payload time and exit count, and the direct daily and season totals from `/storageStatus`. Keep a camera or captain's tally through any operator-selected restart. Afterward compare the new heartbeat boot and current time, the direct Gate count and the audit badge on a witnessed exit. Preserve any discrepancy for reconciliation against the exit log and camera. The entrance-minus-exit difference alone cannot establish missed exits.

## Saturday stress test and the 17:10 reset

**Field result: failed.** Real-time exit reporting was unavailable during the show, the occupancy card continued to display a number, and live reports were observed again after the operator rebooted Gate. Five observed exits after the reboot verify recovery for that interval. The reporting failure remains open.

Greg observed that the displayed three exits did not clear at the expected 17:10 Gate reset. The last heartbeat supplied from before the restart was stamped 13:00:43. The field record therefore has no current MQTT sample at the reset deadline. With the pre-show season reading of 5,178, the 18:07:44 season increase was 236 (5,414 minus 5,178), exactly the local daily count of 236. At reboot the same comparison gives 283 (5,461 minus 5,178). Both readings support a local reset that cleared the three earlier exits. Neither timestamps the reset.

Gate calculates the reset deadline from its configured start and reset offset using the local RTC. It saves `showResetDate` with the daily checkpoint and attempts to publish the resulting daily count. For a read-only check after close, use the December 5 file `/GC/2026/ClosedCounts-20261205.bin` from the next Gate backup. Validate the record checksum and date before reading `showResetDate`. A marker of `20261205` confirms the reset was recorded that day. The marker has no time of day. The park broker evidence below confirms that Gate had no established MQTT session at the reset deadline.

Greg requires automatic notice on his phone through Home Assistant as well as the park tablets and HA notification panel. Show Controls owns the receiver-side heartbeat and opening reset alarms. A stale heartbeat before opening and an unconfirmed daily exit reset after the configured opening offset must each raise a warning, even when the other counter is healthy. For a normal 17:10 opening reset the monitor records the 17:09 count and checks for a fresh zero by 17:10:45. A later car or reboot cannot confirm the earlier reset. The [alarm installation and field check](https://github.com/Gregovate/MSB-Show-Controls/blob/main/ha/README.md#car-count-audit) includes a test push to the selected handset. Park installation and phone receipt need operator verification.

For the December 5 reconstruction, use the timestamped passage rows in the closed-night Car and Gate backups to rebuild entry and exit flow. An occupancy history also needs a credible starting balance and the respective count windows. Gate's logged occupancy column depends on the last entrance report it received. Recalculating from individual passage times avoids propagating a stale entrance value through the outage. Camera evidence is needed wherever the logs cannot account for physical crossings, including the reboot interval.

## December 6 review of the Gate SD files

Greg collected `ExitLog.csv`, `ShowSummary.csv`, `ShowSummaryBuckets.csv` and `ClosedCounts-20261205.bin` in `Gate-Dec5-20261206-084346-136.zip`. The ZIP passed its CRC checks. Its SHA-256 is `60a6fb70b3340545392ec62eb2a3ce93697d6bc2cc770a013cca814f6af89134`.

The December 5 log has 1,007 time-ordered rows with consecutive exit numbers 1 through 1,007. The first is at 17:17:29 and the last at 21:23:52. Counting those rows by hour gives 203, 267, 284, 240 and 13. The bucket report and the snapshot's official hour counters agree in every bucket. The cumulative report reads 203, 470, 754, 994 and 1,007. Season exits increased from 5,178 to 6,185.

The dated, 224-byte closing snapshot passed its firmware checksum (`0x74370873`). It marks the official counts complete and records the opening reset for December 5. The reset has no timestamp. The daily counter at close reads 1,010. The hour starting at 22:00 contains three exits outside the official window, which accounts for the difference from 1,007. The pre-show three displayed in Home Assistant cannot account for those three late exits.

For every exit numbered 1 through 279, adding the exit number to the logged occupancy gives exactly seven. Gate was computing occupancy using a stale entrance total. At 18:16:27 exit 279 recorded −272 in park. Exits 280 through 283 recorded `unknown`. Exit 283 is at 18:17:13. After the reported 18:17:20 reboot, exit 284 at 18:17:41 recorded 138 in park, implying an entrance total of 422. Exit 422 at 18:46:53 also recorded unknown occupancy. These files show uninterrupted numbering across the reboot and establish that Gate kept logging while live reporting failed. They cannot establish whether a vehicle crossed while the hardware was restarting or establish the initiating network fault.

The evidence supports keeping the official Gate total. Keep the unresolved pre-boot journal records until device recovery verification and the documented [storage incident acknowledgement](NightlyJournal.md#inspect-an-actual-fault). The four SD files do not identify the specific held flash sequence.

## Single park broker and December 5 diagnosis

Greg confirmed that the park uses **one MQTT broker at 192.168.3.20:1883**. The multiple-broker reproduction below describes a defect in an old configuration path. It does not reproduce the interruption on the confirmed single-broker setup. With exactly one configured broker, the installed Gate reconnect source, the shared Gate candidate and the shared Car candidate each resumed publishing a current total to an independent subscriber after an ordinary broker restart. The test used Mosquitto 2.0.21, PubSubClient 2.8, the production MQTT socket wrapper and reconnect code, and host clock and I/O adapters. The counts in the test were fixtures.

### Park broker evidence

The uploaded extract was `Gate-Mosquitto-Dec05-_ue2k1hw.zip`, SHA-256 `075085cfef19b3732862a6b8c2de410457aa25af3e58c2c921c256ccf0e69514`. Its coverage report gives 4,165 dated rows across all 341 minutes from 12:50 through 18:30 CST. The filter retained 24 rows. Line numbers refer to Greg's original export.

| Park time | Source lines | Broker observation |
| --- | --- | --- |
| 13:01:18 and 13:01:20 | 2981, 2983 | Mosquitto disconnected Gate, then Car two seconds later. Both reasons were `exceeded timeout`. Gate's last observed HA heartbeat was 35 seconds before its timeout. |
| 13:39:32 | 3445–3446 | Mosquitto accepted Car again, 38 minutes 12 seconds after its timeout. |
| 16:09:38 | 5260–5262 | Mosquitto recorded another accepted Car connection from the same address and closure of the previous session. |
| 18:16:38–18:17:13 | 6814–6831 | Gate's first recorded connection after the timeout was accepted at 18:16:38, a gap of 5 hours 15 minutes 20 seconds. Four connections began ten seconds apart and each ended after five seconds with `connection closed by client`. These connections preceded the reported 18:17:20 reboot. |
| 18:17:18 and 18:17:24 | 6834–6840 | Mosquitto accepted Gate at 18:17:18. At 18:17:24 a fresh connection from the same IP with the same client ID took over the session. This aligns with the recorded reboot. The 18:17:29 Gate heartbeat reported 283 exits. |

The two timeouts establish a shared timing, and Car's return establishes broker availability to Car by 13:39. Gate's HTTP count reached 243 at 18:09 while it still lacked a recorded broker connection. The short sessions establish that Gate could reach the broker and authenticate before reboot. The extract shows no broker restart or counter authentication rejection in the window. It contains no per-message publish detail to establish delivery during the short sessions.

The installed Gate code waits until its next five-second retry check to process a completed handshake. It explicitly disconnects if the required entrance-count subscription cannot be sent. The candidate processes a completed handshake on the next foreground pass. This identifies a code path to test against the five-second closures. The broker does not record which client code closed those connections or whether earlier attempts failed before reaching it. The cause of the five-hour gap remains open. Greg operates an unmanaged park network without accessible historic association logs. The candidate exposes the current MQTT state, attempt count, and failed-attempt count over the counter's existing read-only HTTP status route. These counters start at boot. The installed December 5 version did not expose them.

In a separate host test, a single Mosquitto broker stayed up. The harness paused Gate's MQTT servicing after an independent subscriber received the fixture total of 3, changed the fixture to 283 and waited for the broker to explicitly log that the Gate client had exceeded its timeout. Once servicing resumed, the subscriber received 283 from the same counter process. Both the installed Gate source and the candidate passed. This exercised recovery after a broker-enforced keepalive timeout. That test did not reproduce the prolonged silence or short sessions.

### Signal strength and reconnect timing

Gate's 13:00:43 heartbeat reported Wi-Fi RSSI of **−52 dBm**, 35 seconds before Mosquitto timed out Gate. Its 18:17:29 heartbeat after the reboot reported **−56 dBm**. Both samples show strong reception. During the gap, the 18:07 and 18:09 HTTP responses independently establish that the laptop could reach Gate while HA still showed three exits. The available evidence gives no positive indication of weak Wi-Fi. It does not measure RF conditions throughout the gap or show whether every attempted connection reached the broker.

In a single-broker host test the Wi-Fi adapter stayed connected. The harness made the first local send of Gate's required MQTT subscription return `EAGAIN` on four successive connections. Gate's production socket wrapper closed each incomplete session. With the installed source the four closes followed the CONNECT write by 5.01–5.04 simulated seconds, and CONNECT writes were 10.06–10.08 seconds apart. That reproduces the five-second lifetimes and ten-second start spacing seen from 18:16:38. With the candidate the closes occurred on the next foreground pass (50–60 simulated milliseconds in this harness) and retries were about five seconds apart. In both runs Mosquitto accepted five connections and an independent subscriber received the current total on the fifth, without restarting the counter. The broker, PubSubClient 2.8, and socket wrapper were real. Local send failures and the accelerated device clock were test inputs. The park log cannot identify a failed subscription write or explain the preceding five hours without a recorded Gate connection.

Both projects now use the same single-broker implementation in `26.12.05.2-review`. See [the shared networking and source comparison](Shared_Counter_Firmware.md). Hardware validation remains open.

### Extract the December 5 Mosquitto evidence

On the park Home Assistant Mosquitto broker **Log** tab, clear the search box. Use the download arrow above the messages. Choose **All** if offered, otherwise the largest available number of lines. Keep the downloaded text file as the original. The search box alone can miss connections identified only by address.

Run `python .\tools\extract_dec5_broker_log.py` from this checkout on the laptop. Choose the downloaded log in the file picker, or pass its quoted path as the final argument. The tool streams the file locally, writes a new ZIP under `%LOCALAPPDATA%\MSB-Recovery` and prints its full path. The ZIP contains:

- `coverage.txt` gives the earliest and latest timestamps in the full export, dated activity in the requested window, and matching line count.
- `counter-events.txt` gives source line numbers and broker messages from **12:50–18:30 inclusive, park time**. It includes session events for Gate and Car by client ID or IP, broker startup/shutdown, and inbound heartbeat or live count publishes when Mosquitto logged them.

If the export begins after the incident and the park HA Terminal is available, run the following there. It reads up to 100,000 of the newest retained broker entries into a uniquely named file in the HA shared folder.

```sh
dir=$(mktemp -d /share/Gate-Mosquitto-XXXXXX) && ha addons logs core_mosquitto --lines 100000 > "$dir/mosquitto.log" && echo "$dir/mosquitto.log"
```

From the laptop file picker, open `\\192.168.3.20\share` and select that file. If HAOS rebooted in the interval, use **Settings → System → Logs → Mosquitto broker → Show HAOS startups** to select the earlier startup if retained, and extract it separately. Missing dated rows or missing client matches leave the disconnect cause unresolved.

## Earlier multiple-broker experiment (superseded for the park)

The installed Gate source starts the broker handshake on a worker task. Its foreground retry loop started again at the first broker each time it polled for the result. After the first broker failed, Gate started the second broker. When that attempt failed, the foreground consumed the second broker's failure while positioned at the first broker and started the second broker again. In a three-broker test the attempt order was 1, 2, 2, 2, 2, 2, 2, 2. The restored first broker was never retried. At the park a reboot returned the exit count to MQTT. The park broker evidence above records the two timeouts and the late Gate reconnects. The earlier multiple-broker result does not establish the cause of the park interruption.

Gate candidate `26.12.05.1-review` keeps the broker index until that broker's handshake and required entrance-count subscription have been processed. It advances once on failure, cycles back to the first broker and republishes the current counts on reconnection. Each handshake still runs on the background task. A working alternate connection stays in use until it disconnects. The Car firmware uses a single configured MQTT server and has no equivalent selection loop.

| Verification | Result |
| --- | --- |
| Installed source, established primary broker goes offline, then comes back | Host reproduction stayed disconnected while the counter process kept running. |
| Candidate, identical outage | The existing process reconnected and sent the absolute exit total accumulated during the outage. |
| Independent subscriber and local Mosquitto 2.0.21 | With PubSubClient 2.8, Gate's production socket wrapper, a host TCP adapter and an accelerated clock, the subscriber saw the fixture value 3 initially. After the broker restarted it saw no new count with the old source over 50 simulated seconds. The candidate delivered the fixture value 283 without restarting Gate. |
| Other host cases | Single broker, third broker, failed worker creation, required subscription write failure, repeated disconnects and Wi-Fi recovery. |
| ESP32 and park | Operator build and field verification outstanding. This test does not establish the number of physical exits during the incident. |

The historical regression test was `test_gate_broker_retry.py`. Both projects now run `python -m unittest discover -s tests -p test_mqtt_broker_retry.py` for single-broker operation. The file manager's existing read-only `/storageStatus` response now includes `mqttState`, `mqttBrokerSlot` (one-based, zero before the first attempt), `mqttConnectAttempts` and `mqttFailedAttempts` since boot. These are local session diagnostics. End-to-end confirmation comes from a fresh Gate heartbeat and the same new exit in Home Assistant and the Gate's direct count.

For field acceptance, observe the direct Gate status and Home Assistant on a witnessed exit. A controlled broker interruption belongs on an isolated test network or in an operator-selected maintenance window. Confirm that counts taken offline reach Home Assistant when the broker returns, the heartbeat boot timestamp stays the same and the current timestamp advances. During a recurrence, compare the broker's accepted connection times to changes in the device's local attempt and failure counters.

## Paired reporting recovery candidate

Version `26.12.05.3-review` adds a broker round trip independent of both the 30-second telemetry heartbeat and MQTT keepalive. In the silent-publish comparison, the previous candidate kept its TCP connection and its subscriber stayed at 3. The revised Gate reconnected and delivered 283 through the same live broker. No hardware reboot or count correction was involved. The December 5 field gap still has no established initiating cause. The [shared firmware record](Shared_Counter_Firmware.md#december-5-silent-reporting-recovery) describes the fault injection, the Car result and the limits of the test.

### December 6 pre-reboot storage warning

Both counters reported firmware `26.12.06.1-review`. Gate held 2,228 free slots and reported `PREBOOT_PASSAGE_UNCONFIRMED`. The old check looked for an individual recovery archive file before the clean interval. It could raise that warning even when Gate successfully appended the passage to ExitLog.csv.

In `26.12.06.2-review` both counters can verify a complete closed show across a mid-show restart. The host verifier passed on the four files in Greg’s December 6 ZIP using simulated flash events derived from those rows. Tests also rejected missing, duplicate and modified passages and a damaged checkpoint. The ZIP contains no flash dump. The installed Gate must independently compare its own flash records and production card before extending its clean receipt. Successful verification clears the device warning. Bank release stays overnight.

On December 6, Gate booted `26.12.06.2-review` at 14:21:00 park time. By the 14:22:29 heartbeat, its MQTT status showed an empty `sdRecoveryReason`, SD health `OK`, `countsReady=true` and journal maintenance `IDLE`. The file manager also showed idle maintenance, 6,185 season exits, zero daily exits and 2,228 free journal records. This confirms the pre-reboot storage warning cleared on the installed Gate with the season count intact. Flash space reclamation is scheduled for the next midnight-to-6 a.m. window. MQTT was connected at this check. Recovery after a broker interruption remains a separate field test.
