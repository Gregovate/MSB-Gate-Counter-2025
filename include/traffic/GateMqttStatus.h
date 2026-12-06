#pragma once

// Read-only diagnostics for the web task. Slot numbers follow the configured
// broker order. Attempts and failures count from boot and never touch the SD.
struct GateMqttStatus {
    const char* state;
    int brokerSlot;
    unsigned long attempts;
    unsigned long failures;
};

GateMqttStatus gateMqttStatus();
