#ifndef MOISTURE_MONITOR_H
#define MOISTURE_MONITOR_H

#define PUMP_PIN 6
#define PUMP_OFF LOW
#define PUMP_ON HIGH
#define sensorPin 1   

#define ADC_DRY 0.0f
#define ADC_WET 4095.0f
#include <Arduino.h>
#include "LiquidCrystal_I2C.h"
#include "global.h"


void moisture_monitor(void *pvParameters);


#endif
