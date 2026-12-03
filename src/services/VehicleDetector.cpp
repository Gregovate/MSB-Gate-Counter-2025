#include "traffic/Firmware.h"
#include "traffic/MagneticDiagnostics.h"

// Extracted from the production baseline; behavior fixes are separate changes.
void logSensorStates() {
    if (!loggingEnabled || productionBlocked() || (productionActive() && !officialShowNow())) return; // Do not log if logging is disabled

    static unsigned long lastLogTime = 0; // Prevent excessive logging
    unsigned long currentTime = millis();

    if (currentTime - lastLogTime >= 100) { // Log every 100 ms
        lastLogTime = currentTime;

        // Legacy optional beam trace: observe without altering detector state.
        const int beamBRaw = digitalRead(beamBPin);
        const int beamARaw = digitalRead(beamAPin);

        // Log to Serial Monitor (or save to SD card)
        Serial.printf("%lu,%d,%d\n", currentTime, beamBRaw, beamARaw);

        // OPTIONAL: Log to CSV file on SD card
        File logFile = recordingOpen(fileName10, FILE_APPEND);
        if (logFile) {
            logFile.printf("%lu,%d,%d\n", currentTime, beamBRaw, beamARaw);
            logFile.close();
        } else {
            Serial.println("Failed to open sensorLog.csv");
        }
    }
}

void countTheCar() {
    serviceCountState(false); // Captured event date owns rollover, even after a stall.
    serviceEventReset(); // Apply an armed logical reset before this event increments.
    // A season transition must finish before we change its durable baseline.
    if (productionBlocked() || (!productionActive() && productionDateMatches()))return;
    if (productionActive() && !countEventClockValid()) {
        // Preserve each qualified crossing with its beam timing. The clock
        // gap still marks the closing report for review.
        activateTrafficVehicleEvent();
        recordPendingVehicle();
        noteUnqualifiedClock();
        return;
    }
    // Keep the live counter and detector feedback running between shows.
    // Only eligible passages get a vehicle record in the season archive.
    const bool recordPassage = !productionActive() || officialShowNow();
    if (!countEventCanApply()) {
        // A missing baseline can also coincide with an off-hours crossing.
        // Keep the event unassigned until its totals can be reconciled.
        activateTrafficVehicleEvent();
        recordPendingVehicle();
        return;
    }
    if (recordPassage) activateTrafficVehicleEvent();
    DateTime now = countEventTime();

    // Build a fresh timestamp string (do NOT use now.toString(buf2) here)
    char timeBuf[25];
    snprintf(timeBuf, sizeof(timeBuf),
             "%04d-%02d-%02d %02d:%02d:%02d",
             now.year(), now.month(), now.day(),
             now.hour(), now.minute(), now.second());

    // Serial log
    Serial.print(timeBuf);
    Serial.print(", Time to pass = ");
    Serial.println(timeToPassMS);

    totalDailyCars++;

    // Increment hourly car count
    int currentHour = now.hour();
    hourlyCount[currentHour]++; // Live MQTT buckets include equipment checks at any hour.


    // Publish current hour's data to MQTT (NEW tree)
    // Final form: msb/traffic/GateCounter/Cars/hour/07
    char hourlyTopic[120];  // GAL 25-11-24: expanded for new bucketed paths
    snprintf(hourlyTopic, sizeof(hourlyTopic),
             "%s%02d", MQTT_PUB_CARS_HOURLY, currentHour);


    // increase Show Count only when show is open
    if (recordPassage) recordOfficialVehicle();


    inParkCars = carCounterCars-totalDailyCars;

    // Publish the accepted RAM count immediately. SD durability is reported
    // separately; a publication does not claim checkpoint success.
    publishMQTT(MQTT_PUB_EXIT_CARS, String(totalDailyCars), true);
    publishMQTT(MQTT_PUB_INPARK_CARS,occupancyText(),true);
    const bool flashSaved = commitCountJournal();
    drawExitCount();
    publishMQTT(MQTT_PUB_SHOWTOTAL, String(totalShowCars), true);
    publishMQTT(hourlyTopic, String(hourlyCount[currentHour]), true);
    publishMQTT(MQTT_PUB_TIME,timeBuf);
    // A failed journal append still needs the independent SD checkpoint now.
    // On a healthy journal the aggregate files can follow the next passage.
    if (!flashSaved) persistCountState();
    queuePassageExports(recordPassage);
    if (!recordPassage) return;

    inParkCars = carCounterCars - totalDailyCars;

    // One append per eligible passage, regardless of the season file size.
    // Keep the existing field order, spacing and Arduino println line ending.
    char row[128];
    const int length = snprintf(row, sizeof(row), "%s, %lu, %d, %s, %lu, %lu\r\n",
        timeBuf, static_cast<unsigned long>(timeToPassMS),
        productionActive() ? officialDailyPassages() : totalDailyCars, occupancyText().c_str(),
        static_cast<unsigned long>(abFollow_ms), static_cast<unsigned long>(timeBetweenCars_ms));
    File log = sdAvailable ? recordingOpen(fileName6, FILE_APPEND) : File();
    const bool complete = log && length > 0 && size_t(length) < sizeof(row) &&
        log.write(reinterpret_cast<const uint8_t*>(row), size_t(length)) == size_t(length);
    if (complete && productionActive()) {
        const uint32_t date=now.year()*10000UL+now.month()*100UL+now.day();
        observePassageAppend(date,log.position(),row,static_cast<size_t>(length));
    }
    log.close();
    if (!complete) {
        Serial.println(F("SD passage log append failed"));
        noteStorageIncident("PASSAGE_APPEND_FAILED");
    }
}

namespace {uint32_t bothClearAt=0,clearBeforePassage=0;bool wasBothClear=false;}
namespace {
struct ExitTiming {
    uint32_t previousSample = 0, overlap = 0, firstB = 0;
    bool previousBoth = false, sawB = false;

    void observe(uint32_t currentMillis, bool rawA, bool rawB) {
        // Integrate intervals between captured beam edges for the accepted passage.
        if (gateDetectState == WAITING_FOR_CAR) {
            overlap = 0;
            sawB = false;
        } else if (previousBoth) {
            overlap += currentMillis - previousSample;
        }
        if (gateDetectState == BEAM_A_HIGH && rawB && !sawB) {
            firstB = currentMillis - beamATripTime_ms;
            sawB = true;
        }
        previousSample = currentMillis;
        previousBoth = rawA && rawB;
    }

    void publish(unsigned long total) const {
        char timing[64];
        snprintf(timing, sizeof(timing), "%lu,%lu,%lu", (unsigned long)firstB,
                 (unsigned long)overlap, total);
        publishMQTT("msb/traffic/GateCounter/Sensors/lastExitTiming", timing, true);
    }
} exitTiming;
}

void processBeamSample(uint32_t currentMillis,bool rawA,bool rawB) {
    exitTiming.observe(currentMillis, rawA, rawB);
    setCountEventMillis(currentMillis);
    if(!rawA && !rawB && !wasBothClear)bothClearAt=currentMillis;
    wasBothClear=!rawA && !rawB;
    sampleMagneticDiagnostics(rawA,rawB);
    stableRawA=rawA;stableRawB=rawB;
    // Map to internal + MQTT semantics (unchanged from 25.11.21.1):
    // 1 = broken, 0 = clear
    beamAState = (stableRawA == HIGH) ? 1 : 0;
    beamBState = (stableRawB == HIGH) ? 1 : 0;

    // Replay every captured edge through the detector below. A live beam tile
    // may only show a debounced change that still agrees with the pin.
    if (beamBState != lastBeamBState && digitalRead(beamBPin)==beamBState && mqttOnline() &&
        mqtt_client.publish(MQTT_PUB_BEAM_B_STATE, beamBState ? "1" : "0", true)) {
        lastBeamBState = beamBState; // Retry a failed clear on the next sample.
    }
    if (beamAState != lastBeamAState && digitalRead(beamAPin)==beamAState && mqttOnline() &&
        mqtt_client.publish(MQTT_PUB_BEAM_A_STATE, beamAState ? "1" : "0", true)) {
        lastBeamAState = beamAState; // Retry a failed clear on the next sample.
    }

    bool aBroken = (beamAState == 1);
    bool bBroken = (beamBState == 1);

    switch (gateDetectState) {

        case WAITING_FOR_CAR: {
            unsigned long now = currentMillis;

            // -----------------------------------------
            // Idle Beam Health Check (no car in progress)
            // -----------------------------------------

            // Beam A health
            if (aBroken) {
                if (firstBeamHealth_ms == 0) {
                    firstBeamHealth_ms = now;  // start timing
                } else if ((now - firstBeamHealth_ms) >= gateCounterTimeout && !gateStuckAlarmActive) {
                    publishMQTT(MQTT_COUNTER_LOG, "Beam A stuck HIGH (idle)");
                    publishMQTT(MQTT_PUB_ALARM, "ALARM_GATE_STUCK", true);
                    gateStuckAlarmActive = true;
                }
            } else {
                firstBeamHealth_ms = 0;
            }

            // Beam B health
            if (bBroken) {
                if (secondBeamHealth_ms == 0) {
                    secondBeamHealth_ms = now;  // start timing
                } else if ((now - secondBeamHealth_ms) >= gateCounterTimeout && !gateStuckAlarmActive) {
                    publishMQTT(MQTT_COUNTER_LOG, "Beam B stuck HIGH (idle)");
                    publishMQTT(MQTT_PUB_ALARM, "ALARM_GATE_STUCK", true);
                    gateStuckAlarmActive = true;
                }
            } else {
                secondBeamHealth_ms = 0;
            }

            // Clear stuck alarm when both beams recover in idle
            if (!aBroken && !bBroken && gateStuckAlarmActive) {
                publishMQTT(MQTT_PUB_ALARM, "CLEAR", true);
                gateStuckAlarmActive = false;
            }

            // -----------------------------------------
            // Normal entry into car detection
            // -----------------------------------------
            // Start on Beam A broken while B is still clear
            if (aBroken && !bBroken) {
                clearBeforePassage=currentMillis-bothClearAt;
                beamATripTime_ms = currentMillis;
                gateDetectState  = BEAM_A_HIGH;

                // NEW: reset one-shot timeout log at event start (per-event determinism)
                abTimeoutLogged = false;

                publishMQTT(MQTT_COUNTER_LOG, "Beam A broken (event start).");
            }

            break;
        }

        case BEAM_A_HIGH:
            // Beam B follows → validate minimum activation
            if (bBroken) {

                // A→B FOLLOW TIMING (correct location)
                abFollow_ms = currentMillis - beamATripTime_ms;
                publishMQTT(MQTT_PUB_BEAM_AB_MS, String(abFollow_ms));

                // Validate minimum activation
                unsigned long timeBeamsHigh = currentMillis - beamATripTime_ms;

                if (timeBeamsHigh >= minActivationDuration) {
                    bothBeamsBroken_ms = currentMillis;
                    carPresentFlag = true;
                    gateDetectState = BOTH_BEAMS_HIGH;

                    // Leaving BEAM_A_HIGH via success path → reset log flag
                    abTimeoutLogged = false;

                    publishMQTT(MQTT_COUNTER_LOG, "State changed: Both beams High.");
                }
            }
            // If A clears before B breaks → reset
            else if (!aBroken) {
                gateDetectState = WAITING_FOR_CAR;

                // Leaving BEAM_A_HIGH via reset path → reset log flag
                abTimeoutLogged = false;

                publishMQTT(MQTT_COUNTER_LOG, "Beam A cleared before Beam B. Reset.");
            }

            // If B never follows within maxABFollow_ms → DIAGNOSTIC ONLY (do NOT reset)
            if (!bBroken && (currentMillis - beamATripTime_ms > maxABFollow_ms)) {
                if (!abTimeoutLogged) {
                    publishMQTT(
                        MQTT_COUNTER_LOG,
                        "Beam A->B follow exceeded maxABFollow_ms (NO RESET). Continuing to wait for Beam B."
                    );
                    abTimeoutLogged = true;
                }
            }

            break;

        case BOTH_BEAMS_HIGH:
            // Stuck-vehicle alarm
            if ((currentMillis - beamATripTime_ms) >= gateCounterTimeout) {
                if (!gateStuckAlarmActive) {
                    publishMQTT(MQTT_PUB_ALARM, "ALARM_GATE_STUCK", true);
                    publishMQTT(MQTT_COUNTER_LOG, "Sensor blocked", false);
                    gateStuckAlarmActive = true;
                }
            }

            // When Beam B clears, validate duration and move to count
            if (!bBroken && carPresentFlag) {
                unsigned long brokenDuration = currentMillis - bothBeamsBroken_ms;

                if (brokenDuration >= carDetectMS) {
                    timeToPassMS = currentMillis - beamATripTime_ms;
                    timeBetweenCars_ms = lastCarDetected_ms ? currentMillis-lastCarDetected_ms : 0;
                    lastCarDetected_ms = currentMillis;
                    setTrafficVehicleEvent(currentMillis,timeToPassMS,abFollow_ms,brokenDuration,timeBetweenCars_ms,clearBeforePassage);
                    markMagneticBeamVehicle();countTheCar();
                    carPresentFlag=false;
                    gateDetectState = aBroken ? CAR_DETECTED : WAITING_FOR_CAR;
                    publishMQTT(MQTT_PUB_TTP,String(timeToPassMS),true);
                    publishMQTT(MQTT_PUB_BETWEENCARS_MS,String(timeBetweenCars_ms),true);
                    exitTiming.publish(timeToPassMS);
                    publishMQTT(MQTT_COUNTER_LOG, "Changed state to Car Detected", false);
                } else {
                    carPresentFlag = false;
                    gateDetectState = WAITING_FOR_CAR;
                    publishMQTT(MQTT_COUNTER_LOG, "No car detected (duration too short).");
                }

                publishMQTT(MQTT_PUB_BEAM_B_BROKEN_MS, String(brokenDuration));
                publishMQTT(MQTT_COUNTER_LOG, "Beam B clear. Broken duration: " + String(brokenDuration) + " ms");
                // Clear stuck alarm when event ends
                if (gateStuckAlarmActive) {
                    publishMQTT(MQTT_PUB_ALARM, "CLEAR", true);
                    gateStuckAlarmActive = false;
                }
            }
            break;

        case CAR_DETECTED:
            // A residual blocked beam belongs to the completed vehicle. There
            // is no cooldown; the next passage arms as soon as BOTH are clear.
            if (!aBroken && !bBroken) gateDetectState = WAITING_FOR_CAR;
            break;
    }
}

namespace {
void replayGateSample(uint32_t at, bool a, bool b) {
    // In the installed loop a continuously blocked B is sampled at the
    // A-activation deadline. Preserve that transition in sparse IRQ replay.
    if (gateDetectState == BEAM_A_HIGH && stableRawB) {
        const uint32_t deadline = uint32_t(beamATripTime_ms) + minActivationDuration;
        if (int32_t(at - deadline) > 0) processBeamSample(deadline, stableRawA, true);
    }
    processBeamSample(at,a,b);
}
}
void detectCar(){serviceBeamCapture(debounceDelay,replayGateSample);}
void resetBeamDetectorAfterLoss(){gateDetectState=CAR_DETECTED;carPresentFlag=false;}
