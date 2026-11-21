#ifndef ESPNOW_MANAGER_H
#define ESPNOW_MANAGER_H
#include "global.h"
#define REQUEST_SENSOR 1
#define PUMP_ON 2
#define PUMP_OFF 3

// Giu nguyen thu tu, kieu du lieu va padding nhu ben Sub-Node.
typedef struct {
    int command;
    float soilMoisture;
    bool pumpState;
} DataPacket;

void espnow_init();
bool espnow_ready();
bool espnow_request(int nodeId, int command);
void espnow_monitor(void *pvParameters);
#endif
