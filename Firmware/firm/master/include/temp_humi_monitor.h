#ifndef TEMP_HUMI_MONITOR_H
#define TEMP_HUMI_MONITOR_H
#include "global.h"
void temp_humi_monitor(void *pvParameters);
bool read_ambient(float& temperature, float& humidity);

#endif
