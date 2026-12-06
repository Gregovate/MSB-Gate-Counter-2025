#pragma once
#include "MqttBrokerSettings.h"
#include <cstring>

// Gate's private settings historically held a list of connection profiles.
// Select one profile once. Other profiles are never contacted on retry.
inline MqttBrokerSettings configuredMqttBroker() {
    for (int i = 0; i < mqtt_servers_count; ++i) {
        const auto& profile = mqtt_configs[i];
        if (mqtt_servers_count == 1 ||
            (profile.server && std::strcmp(profile.server, "192.168.3.20") == 0 && profile.port == 1883)) {
            return {profile.server, static_cast<uint16_t>(profile.port), profile.username, profile.password};
        }
    }
    return {}; // Ambiguous legacy settings without a park profile.
}
