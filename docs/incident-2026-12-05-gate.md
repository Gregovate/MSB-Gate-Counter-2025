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

The direct Gate daily and season totals both advanced by 33 between the first reading and the file-manager capture. Home Assistant still displayed a much older exit count in both recordings. Its audit card subtracted that value from current entries even after its validated occupancy became unavailable. The captain reported a Gate failure. Home Assistant's notification concerned loss of occupancy, while the device-specific heartbeat warning appeared on the dashboard.

The storage page reports local state. The beam health indicator reports capture initialization and queue drops. Neither verifies delivery to Home Assistant or counts physical vehicles independently. Gate resumed reporting its accumulated count after the operator rebooted it. The cause of the reporting interruption, sustained reporting after reboot and the number of any missed physical exits remain unverified.

During a recurrence, record the park time, the latest Gate heartbeat payload time and exit count, and the direct daily and season totals from `/storageStatus`. Keep a camera or captain's tally through any operator-selected restart. Afterward compare the new heartbeat boot and current time, the direct Gate count and the audit badge on a witnessed exit. Preserve any discrepancy for reconciliation against the exit log and camera. The entrance-minus-exit difference alone cannot establish missed exits.
