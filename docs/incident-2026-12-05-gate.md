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

**Field result: failed.** Real-time exit reporting was unavailable during the show, the occupancy card continued to display a number, and an operator reboot was required to restore reporting. Five observed exits after the reboot verify recovery for that interval. The reporting failure remains open.

Greg observed that the displayed three exits did not clear at the expected 17:10 Gate reset. The last heartbeat supplied from before the restart was stamped 13:00:43. The field record therefore has no current MQTT sample at the reset deadline. With the pre-show season reading of 5,178, the 18:07:44 season increase was 236 (5,414 minus 5,178), exactly the local daily count of 236. At reboot the same comparison gives 283 (5,461 minus 5,178). Both readings support a local reset that cleared the three earlier exits. Neither timestamps the reset.

Gate calculates the reset deadline from its configured start and reset offset using the local RTC. It saves `showResetDate` with the daily checkpoint and attempts to publish the resulting daily count. For a read-only check after close, use the December 5 file `/GC/2026/ClosedCounts-20261205.bin` from the next Gate backup. Validate the record checksum and date before reading `showResetDate`. A marker of `20261205` confirms the reset was recorded that day. The marker has no time of day. For the remaining reporting fault, compare the park MQTT broker log for client `espGateCounter` around 13:00:43 and the 18:17:20 reboot with the last and first live reports. Record any disconnect reason and reconnect attempts; leave the cause open if those logs are unavailable.
