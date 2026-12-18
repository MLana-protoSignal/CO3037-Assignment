#include "moisture_monitor.h"
#include "espnow.h"
#include <Wire.h>
LiquidCrystal_I2C lcd(33, 16, 2);
// Hien thi do am dat va trang thai PUMP len LCD 16x2.
static void lcd_show(float moisture, bool ok)
{
    if (!ok) {
        lcd.setCursor(0, 0);
        lcd.print("Sensor error!   ");
    } else {
        lcd.setCursor(0, 0);
        lcd.print("Mois: ");
        lcd.print(moisture, 1);
        lcd.print("%   ");
        lcd.print(ownMac[5],HEX);
        lcd.print("    ");
    }
    lcd.setCursor(0, 1);
    if (digitalRead(PUMP_PIN) == PUMP_ON)
    {
        lcd.print("Pump: ");
        pump_duration--;
        lcd.print((long)pump_duration, 0);
        lcd.print("s ");
        //Serial.print("Pump: ON ");
    }
    else
    {
        lcd.print("Pump: OFF   ");
        //Serial.print("Pump: OFF ");
    }
}

void moisture_monitor(void *pvParameters){
    Wire.begin(11, 12);
    Wire.setTimeOut(50);
    analogReadResolution(12);
    lcd.begin();
    lcd.backlight();
    lcd.clear();
    lcd.setCursor(0, 0);
    lcd.print("LCD + ADC");
    lcd.setCursor(0, 1);
    lcd.print("Starting...");
    vTaskDelay(1000 / portTICK_PERIOD_MS);
    lcd.clear();

    float ADCValue = 0, moisture = 0;

    while (1){
        ADCValue = analogRead(sensorPin);
        bool ok = ADC_DRY != ADC_WET && ADCValue >= 0 && ADCValue <= 4095;
        if (ok) {
            moisture = (ADC_DRY - ADCValue)/ (ADC_DRY - ADC_WET)* 100.0f;
            moisture = constrain(moisture, 0.0f, 100.0f);
        } else {
            moisture = -1.0f;
        }
        glob_moisture = moisture;
        //serial
        // Serial.print("ADC: ");
        // Serial.print(ADCValue);
        // Serial.print("  Moisture: ");
        // Serial.print(moisture);
        // Serial.println("%");
        //------
        espnow_set_moisture(moisture);
        lcd_show(glob_moisture, ok);// nhớ chỉnh lại thành % thay vì ADC
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}
//có thể thay baud rate thành 9600