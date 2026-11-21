#include <cmath>
#include "espnow.h"
#include "gateway.h"
#include <WiFi.h>
#include <esp_now.h>
#include <esp_wifi.h>
#include <esp_idf_version.h>
#include "freertos/queue.h"

struct ReceivedPacket {
    uint8_t mac[6];
    DataPacket data;
};
struct NodeCommand {
    int nodeId;
    int command;
};
static QueueHandle_t receiveQueue = NULL;
static QueueHandle_t commandQueue = NULL;
static bool ready = false;

bool espnow_ready() { return ready; }

static bool configured(int index)
{
    uint8_t empty[6] = {};
    return memcmp(subMacs[index], empty, 6) != 0;
}

static void receivePacket(const uint8_t *mac, const uint8_t *data, int len)
{
    if (len != sizeof(DataPacket) || receiveQueue == NULL) return;
    // Chi nhan goi tu cac Sub da khai bao.
    bool known = false;
    for (int i = 0; i < SUB_COUNT; i++) {
        if (configured(i) && memcmp(mac, subMacs[i], 6) == 0) known = true;
    }
    if (!known) return;
    ReceivedPacket packet = {};
    memcpy(packet.mac, mac, 6);
    memcpy(&packet.data, data, sizeof(DataPacket));
    xQueueSend(receiveQueue, &packet, 0);
}
#if ESP_IDF_VERSION_MAJOR >= 5
static void onDataRecv(const esp_now_recv_info_t *info, const uint8_t *data, int len)
{
    receivePacket(info->src_addr, data, len);
}
#else
static void onDataRecv(const uint8_t *mac, const uint8_t *data, int len)
{
    receivePacket(mac, data, len);
}
#endif

void espnow_init()
{
    if (!WiFi.mode(WIFI_STA) ||
        esp_wifi_set_channel(ESPNOW_CHANNEL, WIFI_SECOND_CHAN_NONE) != ESP_OK) {
        gateway_event("wifi_init_failed");
        return;
    }
    char line[140];
    snprintf(line, sizeof(line),
        "{\"type\":\"main\",\"mac\":\"%s\",\"channel\":%d}",
        WiFi.macAddress().c_str(), ESPNOW_CHANNEL);
    gateway_write(line);
    receiveQueue = xQueueCreate(10, sizeof(ReceivedPacket));
    commandQueue = xQueueCreate(16, sizeof(NodeCommand));
    if (receiveQueue == NULL || commandQueue == NULL || esp_now_init() != ESP_OK ||
        esp_now_register_recv_cb(onDataRecv) != ESP_OK) {
        gateway_event("espnow_init_failed");
        return;
    }
    for (int i = 0; i < SUB_COUNT; i++) {
        if (!configured(i)) {
            gateway_event("mac_not_configured", i + 1);
            continue;
        }
        esp_now_peer_info_t peer = {};
        memcpy(peer.peer_addr, subMacs[i], 6);
        peer.channel = ESPNOW_CHANNEL;
        peer.ifidx = WIFI_IF_STA;
        peer.encrypt = false;
        if (esp_now_add_peer(&peer) != ESP_OK) {
            gateway_event("add_peer_failed", i + 1);
            return;
        }
    }
    ready = true;
}

bool espnow_request(int nodeId, int command)
{
    if (!ready) { gateway_event("espnow_not_ready", nodeId, command); return false; }
    if (nodeId < 1 || nodeId > SUB_COUNT) {
        gateway_event("invalid_node", nodeId, command);
        return false;
    }
    if (!configured(nodeId - 1)) {
        gateway_event("mac_not_configured", nodeId, command);
        return false;
    }
    if (command != REQUEST_SENSOR && command != PUMP_ON && command != PUMP_OFF) return false;
    NodeCommand request = {nodeId, command};
    if (xQueueSend(commandQueue, &request, 0) != pdTRUE) {
        gateway_event("command_queue_full", nodeId, command);
        return false;
    }
    return true;
}

// Chi mot task gui lenh va cho phan hoi, de khong gui don dap vao Sub.
static void send_command(int nodeId, int command)
{
    int index = nodeId - 1;
    if (!configured(index)) return;
    // Bo phan hoi cu da nam trong queue truoc lenh moi.
    ReceivedPacket received;
    while (xQueueReceive(receiveQueue, &received, 0) == pdTRUE) {}
    DataPacket request = {};
    request.command = command;
    if (esp_now_send(subMacs[index], (const uint8_t *)&request, sizeof(request)) != ESP_OK) {
        gateway_event("send_failed", nodeId, command);
        return;
    }
    unsigned long start = millis();
    while (millis() - start < REPLY_TIMEOUT) {
        if (xQueueReceive(receiveQueue, &received, pdMS_TO_TICKS(20)) != pdTRUE) continue;
        if (memcmp(received.mac, subMacs[index], 6) != 0 || received.data.command != command) continue;
        glob_last_reply = millis();
        float soil = received.data.soilMoisture;
        bool valid = std::isfinite(soil) && soil >= 0 && soil <= 100;
        char line[260];
        snprintf(line, sizeof(line),
            "{\"type\":\"soil\",\"node_id\":%d,\"mac\":\"%02X:%02X:%02X:%02X:%02X:%02X\","
            "\"command\":%d,\"soil_moisture\":%.2f,\"sensor_ok\":%s,\"pump_state\":%s}",
            nodeId, received.mac[0], received.mac[1], received.mac[2], received.mac[3],
            received.mac[4], received.mac[5], command, valid ? soil : -1,
            valid ? "true" : "false", received.data.pumpState ? "true" : "false");
        gateway_write(line);
        if (!valid) gateway_event("soil_sensor_error", nodeId, command);
        return;
    }
    gateway_event("reply_timeout", nodeId, command);
}

void espnow_monitor(void *pvParameters)
{
    if (!ready) { vTaskDelete(NULL); return; }
    unsigned long lastPoll = millis() - REQUEST_INTERVAL;
    while (1) {
        NodeCommand request;
        if (xQueueReceive(commandQueue, &request, pdMS_TO_TICKS(20)) == pdTRUE) {
            send_command(request.nodeId, request.command);
        }
        if (millis() - lastPoll >= REQUEST_INTERVAL) {
            lastPoll = millis();
            // Dua vao queue de lenh dieu khien khong phai cho het ca vong polling.
            for (int i = 0; i < SUB_COUNT; i++) {
                if (configured(i)) espnow_request(i + 1, REQUEST_SENSOR);
            }
        }
    }
}
