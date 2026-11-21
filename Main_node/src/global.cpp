#include "global.h"

// Thay tung dong bang MAC STA in tren Serial cua Sub-Node.
// MAC 00:00:00:00:00:00 la chua cau hinh, se khong duoc gui lenh.
const uint8_t subMacs[][6] = {
    {0, 0, 0, 0, 0, 0}, // Sub 1
    {0, 0, 0, 0, 0, 0}  // Sub 2
};
const int SUB_COUNT = sizeof(subMacs) / sizeof(subMacs[0]);
float glob_temperature = -1;
float glob_humidity = -1;
volatile bool glob_sensor_ok = false;
volatile unsigned long glob_last_reply = 0;
TaskHandle_t tempTask = NULL;
