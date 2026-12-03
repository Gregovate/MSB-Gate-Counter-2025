#pragma once
#include "RuntimeState.h"

// Service interface; definitions are compiled once in src/services.
String sPath(const char *fname);
void ensureSeasonFolderExists(int seasonYear);
void initSeasonalPaths();
void saveShowStartDate();
void getShowStartDate();
void getDailyTotal();
void getShowTotal();
void getDayOfMonth();
void getDaysRunning();
void getHourlyData();
void queuePassageExports(bool official);
void servicePassageExports();
void saveDailyTotal();
void saveShowTotal();
void saveDayOfMonth();
void saveDaysRunning();
bool hourlyCsvBusy();
void saveHourlyCounts();
void onHourlyCsvHeartbeat();
void serviceHourlyCsv();
void saveDailyShowSummary();
void getSavedValuesOnReboot();
void checkAndCreateFile(const String &fileName, const String &header = "");
void createAndInitializeHourlyFile(const String &fileName);
void initSDCard();

extern bool sdAvailable;
void checkSdHealth();
