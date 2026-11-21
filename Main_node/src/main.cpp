#include <Arduino.h>
#include <Adafruit_NeoPixel.h>
#include "global.h"
#include "espnow.h"
#include "gateway.h"
#include "temp_humi_monitor.h"

#define NEO_PIN 45
#define LED_PIN 48
#define LED_COUNT 1
//#define BUTTON 

void led_blinky(void *pvParameters)
{
    pinMode(LED_PIN, OUTPUT);
    while (1) {
        digitalWrite(LED_PIN, HIGH);
        vTaskDelay(pdMS_TO_TICKS(1000));
        digitalWrite(LED_PIN, LOW);
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}

void neo_blinky(void *pvParameters)
{
    Adafruit_NeoPixel strip(LED_COUNT, NEO_PIN, NEO_GRB + NEO_KHZ800);
    strip.begin();
    while (1) {
        if (!espnow_ready() || !glob_sensor_ok) {
            strip.setPixelColor(0, strip.Color(50, 0, 0));
        } else if (glob_last_reply != 0 && millis() - glob_last_reply < 1000) {
            strip.setPixelColor(0, strip.Color(0, 50, 0));
        } else {
            strip.setPixelColor(0, strip.Color(0, 0, 50));
        }
        strip.show();
        vTaskDelay(pdMS_TO_TICKS(50));
    }
}

void setup()
{
  Serial.begin(115200);
  xTaskCreate(led_blinky,        "LED Control",   2048, NULL, 2, NULL);
  xTaskCreate(neo_blinky,        "NEO Control",   2048, NULL, 2, NULL);
  xTaskCreate(temp_humi_monitor, "TEMP and HUMI", 2048, NULL, 2, NULL);
}

void loop() { delay(1000); }
