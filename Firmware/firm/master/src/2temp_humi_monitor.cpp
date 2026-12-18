#include <Wire.h>
#include <cmath>
#include "temp_humi_monitor.h"
#include "DHT20.h"
#include "LiquidCrystal_I2C.h"

namespace {
DHT20 dht20;
LiquidCrystal_I2C lcd(0x21, 16, 2);

constexpr unsigned long AMBIENT_MAX_AGE_MS = 6000;
portMUX_TYPE ambientLock = portMUX_INITIALIZER_UNLOCKED;
float latestTemperature = 0.0f;
float latestHumidity = 0.0f;
unsigned long lastSampleTime = 0;

void lcd_show(float temperature, float humidity, bool ok)
{
    lcd.setCursor(0, 0);
    if (!ok) {
        lcd.print("Sensor error!   ");
        lcd.setCursor(0, 1);
        lcd.print("                ");
        return;
    }

    // Them khoang trang de xoa ky tu con lai cua lan hien thi truoc.
    lcd.print("Temp: ");
    lcd.print(temperature, 1);
    lcd.print(static_cast<char>(223)); // Ky tu do tren LCD.
    lcd.print("C   ");

    lcd.setCursor(0, 1);
    lcd.print("Humi: ");
    lcd.print(humidity, 1);
    lcd.print("%   ");
}
}

// Lay cap nhiet do va do am cua cung mot lan do cho ESP-NOW.
bool read_ambient(float& temperature, float& humidity)
{
    portENTER_CRITICAL(&ambientLock);
    temperature = latestTemperature;
    humidity = latestHumidity;
    bool fresh = glob_sensor_ok && millis() - lastSampleTime <= AMBIENT_MAX_AGE_MS;
    portEXIT_CRITICAL(&ambientLock);

    return fresh;
}

void temp_humi_monitor(void *pvParameters)
{
    // DHT20 va LCD dung chung hai day SDA, SCL.
    Wire.begin(SDA_PIN, SCL_PIN);
    Wire.setTimeOut(50);
    dht20.begin();

    lcd.begin();
    lcd.backlight();
    lcd.setCursor(0, 0);
    lcd.print("DHT20 + LCD");
    lcd.setCursor(0, 1);
    lcd.print("Starting...");
    vTaskDelay(pdMS_TO_TICKS(1000));
    lcd.clear();

    while (true) {
        int result = dht20.read();
        float temperature = dht20.getTemperature();
        float humidity = dht20.getHumidity();
        bool ok = result == DHT20_OK
            && std::isfinite(temperature) && temperature >= -40.0f && temperature <= 85.0f
            && std::isfinite(humidity) && humidity >= 0.0f && humidity <= 100.0f;

        // Cap nhat tron bo mau do truoc khi task khac doc ket qua.
        portENTER_CRITICAL(&ambientLock);
        latestTemperature = temperature;
        latestHumidity = humidity;
        lastSampleTime = millis();
        glob_sensor_ok = ok;
        portEXIT_CRITICAL(&ambientLock);

        lcd_show(temperature, humidity, ok);
        vTaskDelay(pdMS_TO_TICKS(DHT_INTERVAL));
    }
}
