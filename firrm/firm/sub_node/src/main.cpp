#include <Arduino.h>
#include <Adafruit_NeoPixel.h>
#include "moisture_monitor.h"
#include "espnow.h"
 
#define NEO_PIN 45
#define LED_COUNT 1 


void neo_blinky(void *pvParameters){

    Adafruit_NeoPixel strip(LED_COUNT, NEO_PIN, NEO_GRB + NEO_KHZ800);
    strip.begin();
    // Set all pixels to off to start
    strip.clear();
    strip.show();

    while(1) {                          
        if (!espnow_ready() || glob_moisture < 0) {
          strip.setPixelColor(0, strip.Color(50, 0, 0)); // Do: loi ESP-NOW / ADC
        } else if (digitalRead(PUMP_PIN) == PUMP_ON) {
          strip.setPixelColor(0, strip.Color(0, 50, 0)); // ko mau: bom bat
        } else {
          strip.setPixelColor(0, strip.Color(0, 0, 0)); // Xanh duong: bom tat
        }
        strip.show();
        vTaskDelay(pdMS_TO_TICKS(50));
    }
}
void led_blinky(void *pvParameters) {
  pinMode(GPIO_NUM_48, OUTPUT); // Initialize LED pin
  while(1) {
    digitalWrite(GPIO_NUM_48, HIGH); // Turn ON LED
    vTaskDelay(pdMS_TO_TICKS(1000));
    digitalWrite(GPIO_NUM_48, LOW); // Turn OFF LED
    vTaskDelay(pdMS_TO_TICKS(1000));
  }
}
// Sub-Node phat AP ten MAC va nhan lenh ESP-NOW tu Main-Node.
 

void setup() {
  // Mã khởi tạo, chạy một lần để tạo các tác vụ
  // Serial.begin(115200);
  espnow_init();
  digitalWrite(PUMP_PIN,LOW);

  xTaskCreate(led_blinky,        "LED Control",   2048, NULL, 2, NULL);
  xTaskCreate(neo_blinky,        "NEO Control",   2048, NULL, 2, NULL);
  xTaskCreate(moisture_monitor,          "MOISE", 2048, NULL, 2, NULL);//đo độ ẩm đất
}


void loop() {
  espnow_process();
  delay(10);
}
