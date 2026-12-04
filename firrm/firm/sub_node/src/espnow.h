#ifndef ESPNOW_MANAGER_H
#define ESPNOW_MANAGER_H

#include <Arduino.h>
#include "global.h"

void espnow_init();
bool espnow_ready();
void espnow_set_moisture(float soilMoisture);
void espnow_process();

#endif
