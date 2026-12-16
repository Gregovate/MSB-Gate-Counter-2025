# Gate Counter Project

**Gate 2026.12.14.1** uses `BeamTimeline` and `PassagePolicy` for exits. Car changed to a separate polling detector in 2026.12.14.3. The December 16 Car candidate changes entrance qualification. This branch updates only the comparison and test manifests for Gate. Gate firmware, GPIO modes, saved settings and exit behavior are unchanged. [Car and Gate comparison](docs/Shared_Counter_Firmware.md#shared-vehicle-detector)

Firmware **2026.12.12.2** automatically clears an unconfirmed close when the saved files match flash. The counter frees verified journal space overnight and keeps a restart checkpoint. See [automatic cleanup and daily backups](docs/NightlyJournal.md) and the [rollover checks](docs/OPERATING_CONTRACT.md#verify-the-day-that-closed-202612121).

Use `YYYY.MM.DD.revision` for `FWVersion` in [src/main.cpp](src/main.cpp). Start at 1 on each local release date and increment for each distinct build released that day. Reflashing the same binary keeps its version. Describe changes in the changelog at the top of that file.

Daytime passages advance live daily and hourly MQTT counts and exercise detector feedback. HA-controlled daily resets and official show recording retain their separate windows. This counter downloads `ExitShowSummary.csv` and `ExitShowSummaryBuckets.csv`. Existing HTTP and SD paths are unchanged. The occupancy viewer explains how individual timestamped passages determine the hourly peak and identifies the counter reporting an archive error. File manager and report controls use Car red or Gate blue. Both report downloads and their HTML/print views convert existing legacy season rows on read. The original files remain available in the season folder.

**November 25 release history.** The paired release **26.11.25.1** changed only the embedded version. The preceding Car .32 and Gate .25 builds were reported installed.

**November 25 handoff for Firmware Refactoring Analysis Part 2.** Resume from `main` in all three repositories. Home Assistant owns the schedule, offsets and dated extension. Both counters consume those settings and return applied state, traffic observations and recording health. The November 24 source baseline was Car .31 / Gate .24. Production testing has been limited. Friday, November 27 is the first public-night field evaluation. November 24 telemetry confirmed both installed versions in TEST. Record Friday’s production observations in the linked system check.

[Show Controls integration and Friday checks](https://github.com/Gregovate/MSB-Show-Controls/blob/main/docs/friday-system-check.md) · [Peer firmware operating contract](https://github.com/Gregovate/MSB-Car-Counter-2024/blob/main/docs/OPERATING_CONTRACT.md)

[Part 2 firmware release and Friday cutover](docs/Production_Cutover_20261124.md)

**Start here:** [Authoritative Car/Gate operating contract](docs/OPERATING_CONTRACT.md) — HA schedule, show-only logging, November 27 test-to-production cutover, Gate's 13-minute travel-time rationale, and implementation status. This overrides historical 24/7 logging notes.

## Overview
The Gate Counter project is designed to monitor vehicle traffic exiting a park using sensors and microcontroller technology. It uses an ESP32 microcontroller to:

- Count vehicles using two infrared beams.
- Log and publish vehicle counts via MQTT.
- Save data to an SD card for persistence and analysis.
- Provide real-time statistics via an OLED display.
- Enable remote monitoring and updates using WiFi and Over-The-Air (OTA) updates.

This system is an essential tool for traffic control and capacity management in parks or similar facilities.

## Features

### Sensors and Detection
- **Beams A and B** use GPIO 32 and GPIO 33 respectively.
- **Magnetic input** on GPIO 25 is diagnostic only.

### Data Management
- Saves hourly, daily, and show-specific vehicle counts to an SD card.
- Provides recovery and persistence across reboots.
- Publishes data via MQTT to a remote server.

### Networking
- Supports multiple WiFi networks using WiFiMulti.
- Publishes car counts, temperature, humidity, and other metrics via MQTT.
- Includes a web server for file operations and remote interactions.

### Real-Time Display
- OLED display provides live updates on vehicle counts, temperature, and other metrics.

### Environmental Monitoring
- Logs temperature and humidity data using a DHT22 sensor.

### Timekeeping
- Synchronizes time using an RTC and NTP server.
- Automates actions such as resetting counts and saving summaries at specific times.

### OTA Updates
- ElegantOTA integration allows for seamless firmware updates.

---

## Documentation

For more detailed information about specific components, see the following:

- [MQTT Reset Topics](docs/mqtt_reset_topics.md): Detailed descriptions of MQTT reset topics and their payloads.
- [Changelog](docs/changelog.md): A history of updates, fixes, and new features in the Gate Counter project.

---

## Operator toolbox

**Collect both passage logs for a count audit.** Run this command on any park PC. The same [PowerShell collector](tools/Collect-CounterPassageLogs.ps1) ships with both counter repos. Close the counter File Manager tabs while it reads their active season directories.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "C:\MSB-GitHub\MSB-Car-Counter-2024\tools\Collect-CounterPassageLogs.ps1"
```

Upload the ZIP at the printed path under `%LOCALAPPDATA%\MSB-Recovery`. A complete ZIP contains the original season files `EnterLog.csv` and `ExitLog.csv`. If a counter fails twice, the collector labels a single-log archive `-PARTIAL.zip` and reports the error.

## Setup Instructions

### Firmware update addresses

[Gate · 192.168.3.30](http://192.168.3.30/update) and [Car · 192.168.3.31](http://192.168.3.31/update) have distinct update destinations. Both projects name their binary `firmware.bin`. To skip the manual file picker, use the address-labeled **Flash over Wi-Fi** action below. [Chrome labels for the browser updater](docs/Counter_IP_Labels.md) work with the installed firmware.

### Building and flashing from any park PC

On the Show PC, laptop and Office PC, open this checkout at `C:\MSB-GitHub\MSB-Gate-Counter-2025`. All MSB repositories follow the same [Windows repository setup](https://github.com/Gregovate/MSB-Show-Controls#windows-repository-setup).

The laptop, Show PC and Office PC share one private build folder. On the laptop, create `G:\Shared drives\Display Folders\Arduino Code\MSB-Counter-Private` with access limited to firmware maintainers. Copy these items into it once.

| Inside the shared folder | Copy from the laptop |
|---|---|
| `CarCounter\secrets.h` | Car project’s `include\secrets.h` |
| `GateCounter\secrets.h` | Gate project’s `include\secrets.h` |
| `lib\ElegantOTAPro-3-1-4\` | The entire ElegantOTA Pro library folder, including its `src` folder and package files |

Pull the current `main` in each counter checkout on the PC you are using. The Windows build uses a project's own `include\secrets.h` when present. On a PC without that file, the compiler reads the matching Car or Gate header directly from the shared folder. Keep the drive mounted for those builds.

Open this counter's existing checkout in VS Code. Its folder can have any name or location. In PlatformIO, expand **Project Tasks → az-delivery-devkit-v4**.

- **General → Build** compiles locally. The first Windows build with a missing ElegantOTA Pro library takes the licensed package from the shared folder and verifies its copy in this project's Git-ignored `lib` directory. Later builds use the local copy.
- **Custom → Gate 192.168.3.30 - Flash over Wi-Fi** builds the firmware, verifies the device identity, sends the image once through ElegantOTA, and waits for the new boot and firmware version. Select this action when ready to reboot the counter. A completed update prints `VERIFIED`. Car uses `192.168.3.31` and Gate uses `192.168.3.30`.
- From the PlatformIO terminal in the project, the equivalent commands are `pio run` and `pio run -t flash_wifi`. The ordinary PlatformIO Upload target remains available for USB.

PlatformIO installs the same AsyncTCP 3.3.2 and ESPAsyncWebServer 3.6.0 versions for both projects. The two park headers and the licensed library stay outside Git. To select a different licensed source explicitly, set `MSB_ELEGANTOTA_SOURCE` to the package directory, its header or its ZIP. A workstation needs the PlatformIO toolchain and access to the counter's IP for Wi-Fi flashing.

1. **Hardware Requirements**:
   - ESP32 microcontroller (DOIT DevKit V1 recommended).
   - DHT22 sensor for temperature and humidity.
   - Two infrared beams for detection and a magnetic input for diagnostics.
   - OLED display (128x64 resolution).
   - SD card and reader module.

2. **Software Requirements**:
   - Arduino IDE with necessary libraries:
     - `ArduinoJson`
     - `PubSubClient`
     - `Adafruit_GFX` and `Adafruit_SSD1306`
     - `RTClib`, `NTPClient`
     - `DHT` and `DHT_U`

3. **Connections**:
   - Connect sensors, SD card, and OLED display to the ESP32 as specified in the code comments.

4. **Configuration**:
   - Edit `secrets.h` to include WiFi credentials.
   - Adjust MQTT topics and server settings as needed.

5. **Deployment**:
   - Upload the firmware using Arduino IDE.
   - Monitor system logs via Serial Monitor for debugging.

---

## Future Enhancements
- Integrate a web-based dashboard for real-time monitoring.
- Add support for additional sensors and analytics.
- Improve power efficiency for extended deployments.

---

For further assistance or to contribute to the project, please contact the developer:
**Greg Liebig**  
Email: `gliebig@sheboyganlights.org`

