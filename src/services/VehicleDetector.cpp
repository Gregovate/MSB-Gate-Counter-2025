#include "traffic/Firmware.h"
#include "traffic/MagneticDiagnostics.h"
#include "traffic/LivePassage.h"
#include "traffic/PassagePolicy.h"
#include <esp_system.h>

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

// Gate has one foreground detector. The shared ring calls these hooks only
// for devices with a separate presentation task.
bool livePassagesEnabled() { return false; }
bool livePassageStartFailed() { return false; }
void resetLivePassageAfterLoss() {}
void resetAccountingPassageAfterLoss() {}

// Keep the publisher identical to Car's LivePassage.cpp. The peer check
// compares the function including its skip, retry and reconnect behavior.
void publishCurrentBeamLevels(bool force) {
    // Single foreground owner. Send one captured sample per service call so
    // an MQTT backlog cannot take over the loop. The accounting and lamp
    // cursors never depend on this cursor or on a successful socket write.
    static bool inSession=false;
    static RawBeamSample sample{};
    static uint32_t last=0, sequence=0, skipped=0, readbacks=0;
    static unsigned pending=0;
    if (!mqttOnline()) { inSession=false; return; }
    // A reconnect runs detectCar() before subscribeDeviceTopics(). Only the
    // latter can start a session. Never publish old offline levels as current.
    if (!force && !inSession) return;
    if (force || !pending) {
        if (!nextRawBeamSample(sample,force)) return;
        const bool resync=force || sample.skippedSlots!=0;
        const unsigned changes=resync ? 3U : (last ^ sample.levels);
        if (!changes) return; // Duplicate interrupt, or an unchanged idle read.
        inSession=true;
        skipped+=sample.skippedSlots;
        if (strcmp(sample.source,"readback")==0) ++readbacks;
        ++sequence;
        pending=changes | 4U;
    }

    // Retain the existing numeric payloads. If any write fails, finish this
    // sample before consuming another. Reconnect supersedes it with a sync.
    if (pending&1U) {
        if (!mqtt_client.publish(MQTT_PUB_BEAM_A_STATE,(sample.levels&1U)?"1":"0",true)) return;
        pending&=~1U;
    }
    if (pending&2U) {
        if (!mqtt_client.publish(MQTT_PUB_BEAM_B_STATE,(sample.levels&2U)?"1":"0",true)) return;
        pending&=~2U;
    }
    // One retained companion record describes the sampled pair. Sequence is
    // per boot. QoS 0 can still lose messages after a successful socket write.
    static const uint32_t bootId=esp_random();
    char payload[192];
    const int used=snprintf(payload,sizeof(payload),
        "{\"bootId\":%lu,\"seq\":%lu,\"uptimeUs\":%llu,\"a\":%u,\"b\":%u,"
        "\"source\":\"%s\",\"skippedSlots\":%lu,\"readbacks\":%lu}",
        static_cast<unsigned long>(bootId),static_cast<unsigned long>(sequence),
        static_cast<unsigned long long>(sample.us),unsigned(sample.levels&1U),
        unsigned((sample.levels>>1)&1U),sample.source,static_cast<unsigned long>(skipped),
        static_cast<unsigned long>(readbacks));
    if (used<=0 || static_cast<size_t>(used)>=sizeof(payload) ||
        !mqtt_client.publish(topic_base_path "/Sensors/beamRaw",payload,true)) return;
    last=sample.levels;
    pending=0;
}

namespace {
traffic::PassagePolicy passage;
uint32_t bothClearAt=0,clearBeforePassage=0;
bool wasBothClear=false;

// Stuck alarms follow continuous beam occupancy, including a beam already
// blocked at boot. No alarm or magnetic reading can qualify or cancel a car.
void observeGateAlarm(uint32_t at,bool a,bool b) {
    if(!a) firstBeamHealth_ms=0;
    else if(!firstBeamHealth_ms) firstBeamHealth_ms=at;
    if(!b) secondBeamHealth_ms=0;
    else if(!secondBeamHealth_ms) secondBeamHealth_ms=at;

    const bool overdue=(a && uint32_t(at-firstBeamHealth_ms)>=gateCounterTimeout) ||
                       (b && uint32_t(at-secondBeamHealth_ms)>=gateCounterTimeout) ||
                       (passage.active && passage.qualified && at-passage.start>=gateCounterTimeout);
    if(overdue && !gateStuckAlarmActive) {
        gateStuckAlarmActive=true;
        publishMQTT(MQTT_PUB_ALARM,"ALARM_GATE_STUCK",true);
        publishMQTT(MQTT_COUNTER_LOG,"Sensor blocked",false);
    } else if(gateStuckAlarmActive && !overdue) {
        // The overdue beam can clear while the next car is already at A.
        gateStuckAlarmActive=false;
        publishMQTT(MQTT_PUB_ALARM,"CLEAR",true);
    }
}

void processBeamSample(uint32_t at,bool a,bool b) {
    sampleMagneticDiagnostics(a,b);
    if(!a && !b && !wasBothClear) bothClearAt=at;
    wasBothClear=!a && !b;

    // The shared policy is the sole authority for a passage. In particular,
    // the next A can start before this exit finishes. Do not add a Gate delay.
    const bool hadB=passage.active && passage.sawB;
    passage.update(a,b,at,minActivationDuration,capturedWaitSetting(false));
    observeGateAlarm(at,a,b);
    if(passage.started) {
        abTimeoutLogged=false;
        clearBeforePassage=passage.fromQueuedA ? 0 : at-bothClearAt;
    }
    if(passage.active && !passage.sawB && a && !abTimeoutLogged &&
       at-passage.start>maxABFollow_ms) {
        abTimeoutLogged=true;
        publishMQTT(MQTT_COUNTER_LOG,"Beam A->B follow exceeded maxABFollow_ms (NO RESET). Continuing to wait for Beam B.");
    }
    if(passage.active && passage.sawB && (!hadB || passage.started) &&
       !strcmp(passage.reason,"PENDING"))
        publishMQTT(MQTT_PUB_BEAM_AB_MS,String(passage.followMs));

    if(!passage.finished) return;
    if(!passage.accepted) return;

    // Date and space the exit at its own debounced B release, even when
    // foreground storage work delayed delivery of several complete vehicles.
    setCountEventMillis(at);
    timeToPassMS=at-passage.start;
    abFollow_ms=passage.followMs;
    timeBetweenCars_ms=lastCarDetected_ms ? uint32_t(at-lastCarDetected_ms) : 0;
    lastCarDetected_ms=at;
    setTrafficVehicleEvent(at,timeToPassMS,abFollow_ms,passage.bMs,timeBetweenCars_ms,clearBeforePassage);
    markMagneticBeamVehicle();
    countTheCar();
    publishMQTT(MQTT_PUB_BEAM_B_BROKEN_MS,String(passage.bMs));
    publishMQTT(MQTT_PUB_TTP,String(timeToPassMS),true);
    publishMQTT(MQTT_PUB_BETWEENCARS_MS,String(timeBetweenCars_ms),true);
    char timing[64];
    snprintf(timing,sizeof(timing),"%lu,%lu,%lu",abFollow_ms,
             static_cast<unsigned long>(passage.overlapMs),timeToPassMS);
    publishMQTT("msb/traffic/GateCounter/Sensors/lastExitTiming",timing,true);
    publishMQTT(MQTT_COUNTER_LOG,"Changed state to Car Detected",false);
}
} // namespace

void detectCar() {
    serviceBeamCapture(debounceDelay,processBeamSample);
    publishCurrentBeamLevels(false);
}

void resetBeamDetectorAfterLoss() {
    // Never bridge missing evidence with an earlier approach or a queued A.
    passage=traffic::PassagePolicy{};
    wasBothClear=false;
    firstBeamHealth_ms=secondBeamHealth_ms=0;
    abTimeoutLogged=false;
}

// Gate consumes its decisions synchronously in the foreground.
bool recordingDecisionsIdle() {
    return !passage.active;
}
