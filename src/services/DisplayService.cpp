#include "traffic/Firmware.h"

// Extracted from the production baseline; behavior fixes are separate changes.
void drawExitCount() {
    // Paint only the two live rows at B-clear. The normal frame owns the clock
    // and fault lines; this path does not read the RTC or the SD card.
    display.fillRect(0,line4,128,line5-line4+8,BLACK);
    display.setTextSize(1);display.setTextColor(WHITE);
    display.setCursor(0,line4);display.printf("Exiting: %d",totalDailyCars);
    display.setCursor(0,line5);display.printf("InPark: %s",occupancyText().c_str());
    display.display();
}

void updateDisplay() {
    if (!countsReady()) {
        display.clearDisplay();
        display.setTextColor(WHITE);
        display.setTextSize(1);
        display.setCursor(0,line1);
        display.println("COUNT RECOVERY");
        display.println("Pending - check HA");
        display.display();
        return;
    }
    DateTime now = rtc.now();
    //float tempF = ((rtc.getTemperature() * 9 / 5) + 32); // Get temperature in Fahrenheit
    int currentHr24 = now.hour();
    int currentHr12 = currentHr24 > 12 ? currentHr24 - 12 : (currentHr24 == 0 ? 12 : currentHr24);
    const char* ampm = currentHr24 < 12 ? "AM" : "PM";

    // Clear display and set formatting
    display.clearDisplay();
    display.setTextColor(WHITE);
    //display.setFont(&FreeSans12pt7b);

    // Line 1: Date and Day of the Week
    display.setTextSize(1);
    display.setCursor(0, line1);
    display.printf("%s %s %02d, %04d", days[now.dayOfTheWeek()], months[now.month() - 1], now.day(), now.year());

    // Line 2: Time and Temperature
    display.setCursor(0, line2);
    display.printf("%02d:%02d:%02d %s  %d F", currentHr12, now.minute(), now.second(), ampm, (int)tempF);

    // Line 3: Days Running and Show Total
    display.setCursor(0, line3);
    display.printf("Day %d  Total: %d", daysRunning, totalShowCars);

    // Line 4: Total Daily Cars
    display.setTextSize(1);
    display.setCursor(0, line4);
    display.printf("Exiting: %d", totalDailyCars);

    //Line 5: In Park Cars
    display.setTextSize(1);
    display.setCursor(0, line5);
    display.printf("InPark: %s", occupancyText().c_str());

    // A normal redraw must never erase a live storage warning.
    if (!sdAvailable) {
        display.fillRect(0,0,128,16,BLACK);
        display.setTextColor(WHITE);display.setTextSize(1);display.setCursor(0,0);
        display.println("SD FAULT");display.println(trafficJournalDurable()?"FLASH SAVING COUNTS":"COUNTS MAY BE UNSAVED");
    }
    // Count visibility remains; these faults require action even when SD is OK.
    if(strcmp(beamCaptureHealth(),"OK") || strcmp(trafficJournalHealth(),"OK")) {
        display.fillRect(0,0,128,16,BLACK);
        display.setTextColor(WHITE);display.setTextSize(1);display.setCursor(0,0);
        display.println(strcmp(beamCaptureHealth(),"OK")?"BEAM CAPTURE FAULT":"FLASH JOURNAL FAULT");
        display.println("CHECK HA / SERIAL");
    }
    // Write to the display
    display.display();
}
