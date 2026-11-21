#ifndef TEMP_HUMI_MONITOR_H
#define TEMP_HUMI_MONITOR_H
#include "global.h"
void temp_humi_monitor(void *pvParameters);
static void lcd_show(float temperature, float humidity, bool ok);

#endif
