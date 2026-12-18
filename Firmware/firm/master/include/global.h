#ifndef GLOBAL_H
#define GLOBAL_H
#include <Arduino.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define DHT_INTERVAL 2000
#define SDA_PIN 11
#define SCL_PIN 12

extern volatile bool glob_sensor_ok;
extern volatile unsigned long glob_last_reply;
#endif
