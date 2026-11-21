#include <cmath>
#include "temp_humi_monitor.h"
#include "DHT20.h"
#include "LiquidCrystal_I2C.h"
DHT20 dht20;
LiquidCrystal_I2C lcd(33,16,2);

static void lcd_show(float temperature, float humidity, bool ok)
{
    if (!ok) {
        lcd.setCursor(0, 0);
        lcd.print("Sensor error!   ");
        lcd.setCursor(0, 1);
        lcd.print("                ");
        return;
    }

    // Dòng 1: nhiệt độ
    lcd.setCursor(0, 0);
    lcd.print("Temp: ");
    lcd.print(temperature, 1);   // 1 chữ số thập phân
    lcd.write(223);              // ký tự độ (°) trong ROM của LCD HD44780
    lcd.print("C   ");           // khoảng trắng để xóa ký tự thừa của lần trước

    // Dòng 2: độ ẩm
    lcd.setCursor(0, 1);
    lcd.print("Humi: ");
    lcd.print(humidity, 1);
    lcd.print("%   ");
}

void temp_humi_monitor(void *pvParameters){
    Wire.begin(11, 12);
    Serial.begin(115200);
    dht20.begin();
    bool ok;
    while (1){
        /* code */
        ok = true;
        dht20.read();
        float temperature = dht20.getTemperature();
        float humidity = dht20.getHumidity();

        // Check if any reads failed and exit early
        if (isnan(temperature) || isnan(humidity)) {
            Serial.println("Failed to read from DHT sensor!");
            temperature = humidity =  -1;
            ok = false;
            //return;
        }

        //Update global variables for temperature and humidity
        glob_temperature = temperature;
        glob_humidity = humidity;

        // Print the results
        
        Serial.print("Humidity: ");
        Serial.print(humidity);
        Serial.print("%  Temperature: ");
        Serial.print(temperature);
        Serial.println("°C");
        lcd_show(glob_temperature, glob_humidity, ok);

        
        vTaskDelay(5000);
    }
    
}