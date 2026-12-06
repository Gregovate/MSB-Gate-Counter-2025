#pragma once
#include "RuntimeState.h"

// Service interface; definitions are compiled once in src/services.
void KeepMqttAlive();
void retryLiveCountPublish();
void debugInPark(const char* reason);
bool topicIs(const char* t, const char* target);
void publishStateExitInPark();
void publishTimingConfig();
void callback(char* topic, byte* payload, unsigned int length);
String occupancyText();
