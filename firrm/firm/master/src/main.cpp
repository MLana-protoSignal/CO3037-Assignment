#include <Arduino.h>
#include <Adafruit_NeoPixel.h>
#include "global.h"
#include "espnow.h"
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
            // Blink red for a Master fault. A Sub-Node fault is solid red.
            strip.setPixelColor(0, strip.Color((millis() / 500) % 2 ? 50 : 0, 0, 0));
        } else if (glob_last_reply != 0 && millis() - glob_last_reply < 1000) {
            strip.setPixelColor(0, strip.Color(40, 0, 40));  // Sub-Node replied recently.
        } else {
            strip.setPixelColor(0, strip.Color(0, 35, 35));  // Master ready.
        }
        strip.show();
        vTaskDelay(pdMS_TO_TICKS(50));
    }
}

void setup()
{
  Serial.begin(115200);
  espnow_init();
  xTaskCreate(led_blinky,        "LED Control",   2048, NULL, 2, NULL);
  xTaskCreate(neo_blinky,        "NEO Control",   2048, NULL, 2, NULL);
  xTaskCreate(temp_humi_monitor, "TEMP and HUMI", 2048, NULL, 2, NULL);
}

void loop() {
    espnow_process();
    delay(5);
}
