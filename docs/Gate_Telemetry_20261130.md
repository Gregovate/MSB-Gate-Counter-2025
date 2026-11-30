# Gate telemetry for the November 30 maintenance window

The 26.11.29.3 candidate adds three observations used by the Show Controls audit dashboard.

| MQTT topic under msb/traffic/GateCounter | Payload | Publication |
| --- | --- | --- |
| Cars/officialExitsDated | Local YYYYMMDD, eligible exits, RTC wall-clock epoch seconds | Alongside ExitTotal after the dated scheduled reset, once the official series is complete |
| System/heartbeat | Adds entranceStamp, the timestamp of the entrance snapshot Gate used for the selected series | Heartbeat; zero before the first accepted message |
| Sensors/lastExitTiming | A to first B, total simultaneous beam blockage, A to B clear, all in milliseconds | One retained message when the detector accepts the exit |

During a lull Gate continues to subtract exits. Home Assistant checks the age of both counters' reports before using a number for traffic guidance. If Gate's entrance snapshot is old but Home Assistant has fresh dated official inputs, the dashboard reports Calculated and shows both source times. Timing is independent of passage debug and preserves the existing acceptance thresholds. Each reported overlap is the sum of the captured intervals for which both debounced beams were blocked. Data loss at the beam capture layer must still be investigated using the device's existing health diagnostics.
