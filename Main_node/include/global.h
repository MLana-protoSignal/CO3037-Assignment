#ifndef GLOBAL_H
#define GLOBAL_H
#include <Arduino.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define ESPNOW_CHANNEL 1
#define REQUEST_INTERVAL 10000
#define REPLY_TIMEOUT 1500
#define DHT_INTERVAL 2000
#define SDA_PIN 11
#define SCL_PIN 12

extern const uint8_t subMacs[][6];
extern const int SUB_COUNT;
extern float glob_temperature;
extern float glob_humidity;
extern volatile bool glob_sensor_ok;
extern volatile unsigned long glob_last_reply;
extern TaskHandle_t tempTask;
#endif
