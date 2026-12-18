#include "espnow.h"
#include "espnow_sensor.h"
#include "moisture_monitor.h"
#include <WiFi.h>
#include <esp_idf_version.h>
#include <esp_mac.h>
#include <esp_now.h>
#include <esp_system.h>
#include <esp_timer.h>
#include <cmath>
#include "freertos/queue.h"

uint8_t ownMac[6];


namespace {
struct Request {
    uint8_t mac[6];
    SensorPacket packet;
};

QueueHandle_t requests;
volatile bool ready;
uint32_t boot;
uint32_t challenge[2];
uint8_t controller[6];
int64_t pumpDeadline;
unsigned long challengeAt, moistureAt;
bool pumpRunning;
float latestMoisture = -1;
portMUX_TYPE soilLock = portMUX_INITIALIZER_UNLOCKED;



void receive(const uint8_t* mac, const uint8_t* data, int length) {
    if (length != sizeof(SensorPacket)) return;
    Request request = {};
    memcpy(&request.packet, data, sizeof(request.packet));
    const auto& packet = request.packet;
    if (packet.protocol != SENSOR_PROTOCOL ||
        (packet.type != SENSOR_REQUEST && packet.type != SENSOR_PUMP_ON && packet.type != SENSOR_PUMP_OFF)) return;
    memcpy(request.mac, mac, sizeof(request.mac));
    xQueueSend(requests, &request, 0);
}

#if ESP_IDF_VERSION_MAJOR >= 5
void onReceive(const esp_now_recv_info_t* info, const uint8_t* data, int length) {
    receive(info->src_addr, data, length);
}
#else
void onReceive(const uint8_t* mac, const uint8_t* data, int length) {
    receive(mac, data, length);
}
#endif

void pumpOff() {
    digitalWrite(PUMP_PIN, PUMP_OFF);
    pumpRunning = false;
}

float freshMoisture() {
    portENTER_CRITICAL(&soilLock);
    float value = millis() - moistureAt <= 4000 ? latestMoisture : -1.0f;
    portEXIT_CRITICAL(&soilLock);
    return value;
}

bool handle(const Request& request, bool authenticated, float soil) {
    const auto& packet = request.packet;
    if (packet.type == SENSOR_REQUEST) {
        if (authenticated) {
            challenge[0] = esp_random();
            challenge[1] = esp_random();
            memcpy(controller, request.mac, sizeof(controller));
            challengeAt = millis();
        }
        return true;
    }
    if (!authenticated) return false;
    if (packet.type == SENSOR_PUMP_OFF) {
        challenge[0] = challenge[1] = 0;
        pumpOff();
        return true;
    }
    if (packet.boot != boot || !(challenge[0] || challenge[1]) ||
        memcmp(packet.challenge, challenge, sizeof(challenge)) != 0 ||
        memcmp(request.mac, controller, sizeof(controller)) != 0 ||
        millis() - challengeAt > CHALLENGE_LIFETIME_MS) return false;
    challenge[0] = challenge[1] = 0;
    if (pumpRunning || !std::isfinite(soil) || soil < 0 || soil > 100 ||
        packet.duration == 0) return false;
    pumpDeadline = esp_timer_get_time() + static_cast<int64_t>(packet.duration)*1000000;
    digitalWrite(PUMP_PIN, PUMP_ON);
    pump_duration = request.packet.duration;
    pumpRunning = true;
    return true;
}
}

bool espnow_ready() { return ready; }

void espnow_init() {
    digitalWrite(PUMP_PIN, PUMP_OFF);
    pinMode(PUMP_PIN, OUTPUT);
    digitalWrite(PUMP_PIN, PUMP_OFF);
    if (!WiFi.mode(WIFI_AP_STA)) return;
    const uint8_t empty[6] = {};
    if (esp_read_mac(ownMac, ESP_MAC_WIFI_STA) != ESP_OK || memcmp(ownMac, empty, sizeof(ownMac)) == 0) {
        //Serial.println("Cannot read Sub-Node STA MAC");
        return;
    }
    char name[sizeof(SENSOR_SSID_PREFIX) + 17];
    snprintf(name, sizeof(name), "%s%02X:%02X:%02X:%02X:%02X:%02X",
             SENSOR_SSID_PREFIX, ownMac[0], ownMac[1], ownMac[2], ownMac[3], ownMac[4], ownMac[5]);
    if (!WiFi.softAP(name, nullptr, SENSOR_CHANNEL)) return;
    requests = xQueueCreate(8, sizeof(Request));
    boot = esp_random();
    ready = requests && esp_now_init() == ESP_OK && esp_now_register_recv_cb(onReceive) == ESP_OK;
    //Serial.printf("%s on channel %u\n", name, SENSOR_CHANNEL);
}

void espnow_set_moisture(float soilMoisture) {
    portENTER_CRITICAL(&soilLock);
    latestMoisture = soilMoisture;
    moistureAt = millis();
    portEXIT_CRITICAL(&soilLock);
}

void espnow_process() {
    float soil = freshMoisture();
    if (pumpRunning && (soil < 0 || esp_timer_get_time()>=pumpDeadline)) pumpOff();
    Request request;
    if (!ready || xQueueReceive(requests, &request, 0) != pdTRUE) return;
    //Serial
    //Serial.printf("[ESP-NOW] Da nhan goi, type=%u\n",
    //static_cast<unsigned>(request.packet.type));
    //-----
    bool authenticated = authenticatedPacket(request.packet, request.mac, ownMac);
    if (!authenticated && request.packet.type != SENSOR_REQUEST) return;
    bool accepted = handle(request, authenticated, soil);
    esp_now_peer_info_t peer = {};
    memcpy(peer.peer_addr, request.mac, sizeof(request.mac));
    peer.channel = SENSOR_CHANNEL;
    peer.ifidx = WIFI_IF_STA;
    if (esp_now_add_peer(&peer) != ESP_OK) return;
    SensorPacket reply = {};
    reply.protocol = SENSOR_PROTOCOL;
    reply.nonce = request.packet.nonce;
    reply.boot = boot;
    reply.moisture = soil;
    reply.type = SENSOR_REPLY;
    reply.flags = (pumpRunning ? PUMP_RUNNING : 0) | (accepted ? COMMAND_ACCEPTED : 0);
    if (authenticated) {
        memcpy(reply.challenge, challenge, sizeof(challenge));
        signPacket(reply, ownMac, request.mac);
    }
    //esp_now_send(request.mac, reinterpret_cast<const uint8_t*>(&reply), sizeof(reply));
    esp_err_t result = esp_now_send(request.mac, reinterpret_cast<const uint8_t*>(&reply), sizeof(reply));

    // if (result == ESP_OK) {
    //     Serial.println("[ESP-NOW] Da yeu cau gui goi phan hoi");
    // } else {
    //     Serial.printf("[ESP-NOW] Loi khi gui: %d\n", static_cast<int>(result));
    // }
    // Allow the Wi-Fi task to transmit before releasing its temporary peer entry.
    vTaskDelay(pdMS_TO_TICKS(30));
    esp_now_del_peer(request.mac); 
}
