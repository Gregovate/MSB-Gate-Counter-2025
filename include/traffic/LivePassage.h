#pragma once

// Interface to the optional Car presentation task. Gate runs only the
// accounting reader. Its display is driven by the committed exit count.
bool livePassagesEnabled();
bool livePassageStartFailed();
void resetLivePassageAfterLoss();
void resetAccountingPassageAfterLoss();
void publishCurrentBeamLevels(bool force);
