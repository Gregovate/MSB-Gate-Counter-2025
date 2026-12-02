# December 1 Gate reporting

The December 1 Front Gate audit recording shows exits holding at 223 as several vehicles leave and later displaying 226. The recording has no broker receipt times. It documents visible lag and cannot determine which individual exits were missed.

In 26.12.01.2, captured beam edges still drive the existing Gate detector. ExitTotal and InParkCars publish together after the flash journal attempt. The seasonal GateHourlyData.csv projection runs only when dirty on a 30-second heartbeat, in bounded blocks with readback verification. Each official exit still appends its own ExitLog.csv row. Beam processing also runs between heartbeat messages. During backlog replay a beam tile publishes a debounced transition only if the physical pin still agrees.

Field check before opening: record the starting ExitTotal, make two qualifying close exits, and compare both beam tiles and each count with the camera. Confirm two separate increments and both beams clear afterward. Host tests cannot measure installed MQTT latency.
