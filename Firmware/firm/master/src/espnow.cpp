#include "espnow.h"
#include "espnow_sensor.h"
#include "global.h"
#include "temp_humi_monitor.h"
#include <Preferences.h>
#include <WiFi.h>
#include <cmath>
#include <esp_idf_version.h>
#include <esp_now.h>
#include <esp_mac.h>
#include <esp_system.h>
#include <esp_wifi.h>
#include "freertos/queue.h"

namespace {
constexpr size_t MAX_PEERS = 8;
constexpr size_t MAX_CANDIDATES = 24;
constexpr uint16_t DEFAULT_POLL_MIN = 30;
constexpr uint16_t MAX_POLL_MIN = 1440;
constexpr unsigned long ACTIVE_POLL_MS = 600;
constexpr unsigned long SCAN_LIFETIME_MS = 120000;

struct Mac { uint8_t bytes[6]; };
struct Candidate { Mac mac; int rssi; };
struct Reply { Mac mac; SensorPacket packet; };
enum class Operation { Poll, Pair, Read, Prime, Start, Stop };
struct Control {
    Operation operation;
    Mac mac;
    unsigned long deadline;
    uint32_t duration;
    char id[33];
};
struct Probe {
    bool active;
    Mac mac;
    uint32_t nonce;
    unsigned long deadline;
    Operation operation;
    char id[33];
};
struct PeerState {
    uint32_t boot;
    uint32_t challenge[2];
    unsigned long challengeAt;
    unsigned long pollAt;
    bool running;
};

Preferences settings;
QueueHandle_t replies;
Mac paired[MAX_PEERS];
PeerState peerState[MAX_PEERS];
uint16_t pollMinutes[MAX_PEERS];
Mac ownMac;
Control controls[16];
size_t controlCount;
Candidate candidates[MAX_CANDIDATES];
size_t candidateCount;
size_t pollIndex;
unsigned long scannedAt;
Probe probe;
volatile bool ready;
char bootId[17];
uint32_t sequenceNumber;

bool equal(const Mac& a, const Mac& b) { return memcmp(a.bytes, b.bytes, 6) == 0; }
bool empty(const Mac& mac) { return equal(mac, Mac{}); }
bool elapsed(unsigned long deadline) { return static_cast<int32_t>(millis() - deadline) >= 0; }

void formatMac(const Mac& mac, char (&text)[18]) {
    const auto* b = mac.bytes;
    snprintf(text, sizeof(text), "%02X:%02X:%02X:%02X:%02X:%02X",
             b[0], b[1], b[2], b[3], b[4], b[5]);
}

bool parseMac(const char* text, Mac& mac) {
    if (strlen(text) != 17) return false;
    for (size_t i = 0; i < 6; ++i) {
        auto digit = [](char ch) -> int {
            if (ch >= '0' && ch <= '9') return ch - '0';
            if (ch >= 'A' && ch <= 'F') return ch - 'A' + 10;
            if (ch >= 'a' && ch <= 'f') return ch - 'a' + 10;
            return -1;
        };
        const int high = digit(text[i * 3]), low = digit(text[i * 3 + 1]);
        if (high < 0 || low < 0 || (i < 5 && text[i * 3 + 2] != ':')) return false;
        mac.bytes[i] = 16 * high + low;
    }
    return (mac.bytes[0] & 1) == 0 && !empty(mac);
}

void receive(const uint8_t* mac, const uint8_t* data, int length) {
    if (length != sizeof(SensorPacket)) return;
    Reply reply = {};
    memcpy(&reply.packet, data, sizeof(SensorPacket));
    if (reply.packet.protocol != SENSOR_PROTOCOL || reply.packet.type != SENSOR_REPLY) return;
    memcpy(reply.mac.bytes, mac, 6);
    xQueueSend(replies, &reply, 0);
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

void scanResult(const char* id, const char* error = nullptr) {
    Serial.printf("{\"version\":1,\"type\":\"espnow_scan\",\"command_id\":\"%s\",\"ok\":%s",
                  id, error ? "false" : "true");
    if (error) {
        Serial.printf(",\"error\":\"%s\"}\n", error);
        return;
    }
    Serial.print(",\"peers\":[");
    for (size_t i = 0; i < candidateCount; ++i) {
        char text[18];
        formatMac(candidates[i].mac, text);
        Serial.printf("%s{\"mac\":\"%s\",\"rssi\":%d}", i ? "," : "", text, candidates[i].rssi);
    }
    Serial.println("]}");
}

void pairResult(const char* id, const Mac& mac, const char* error = nullptr,
                const char* type = "espnow_pair") {
    char text[18];
    formatMac(mac, text);
    Serial.printf("{\"version\":1,\"type\":\"%s\",\"command_id\":\"%s\",\"mac\":\"%s\"",
                  type, id, text);
    if (error) Serial.printf(",\"ok\":false,\"error\":\"%s\"}\n", error);
    else Serial.println(",\"ok\":true}");
}

void sendSample(const Reply& reply, bool authenticated) {
    char text[18];
    formatMac(reply.mac, text);
    Serial.printf("{\"version\":1,\"type\":\"espnow_sample\",\"mac\":\"%s\",\"boot_id\":\"%s_%08lx\","
                  "\"seq\":%lu,\"authenticated\":%s,\"pump_state\":%s",
                  text, bootId, static_cast<unsigned long>(reply.packet.boot), static_cast<unsigned long>(++sequenceNumber),
                  authenticated ? "true" : "false", reply.packet.flags & PUMP_RUNNING ? "true" : "false");
    float moisture = reply.packet.moisture;
    if (std::isfinite(moisture) && moisture >= 0 && moisture <= 100) {
        Serial.printf(",\"soil_moisture\":%.2f", moisture);
    }
    float temperature, humidity;
    if (read_ambient(temperature, humidity)) {
        Serial.printf(",\"temperature\":%.2f,\"air_humidity\":%.2f", temperature, humidity);
    }
    if (probe.operation == Operation::Read) Serial.printf(",\"request_id\":\"%s\"", probe.id);
    Serial.println("}");
}

void sendAck(const Reply& reply) {
    char text[18];
    formatMac(reply.mac, text);
    Serial.printf("{\"version\":1,\"type\":\"espnow_ack\",\"mac\":\"%s\",\"boot_id\":\"%s_%08lx\","
                  "\"seq\":%lu,\"command_id\":\"%s\",\"authenticated\":true,\"success\":%s,\"pump_state\":%s}\n",
                  text, bootId, static_cast<unsigned long>(reply.packet.boot), static_cast<unsigned long>(++sequenceNumber),
                  probe.id, reply.packet.flags & COMMAND_ACCEPTED ? "true" : "false",
                  reply.packet.flags & PUMP_RUNNING ? "true" : "false");
}

void scan(const char* id) {
    candidateCount = 0;
    const int count = WiFi.scanNetworks(false, false, false, 300, SENSOR_CHANNEL);
    for (int i = 0; i < count && i < 256 && candidateCount < MAX_CANDIDATES; ++i) {
        String ssid = WiFi.SSID(i);
        Mac mac;
        if (WiFi.channel(i) != SENSOR_CHANNEL || !ssid.startsWith(SENSOR_SSID_PREFIX)
            || !parseMac(ssid.c_str() + sizeof(SENSOR_SSID_PREFIX) - 1, mac)) continue;
        int rssi = constrain(WiFi.RSSI(i), -127, 0);
        size_t index = 0;
        while (index < candidateCount && !equal(mac, candidates[index].mac)) ++index;
        if (index == candidateCount) candidates[candidateCount++] = {mac, rssi};
        else candidates[index].rssi = max(candidates[index].rssi, rssi);
    }
    WiFi.scanDelete();
    if (esp_wifi_set_channel(SENSOR_CHANNEL, WIFI_SECOND_CHAN_NONE) != ESP_OK || count < 0) {
        candidateCount = 0;
        scanResult(id, "scan_failed");
        return;
    }
    scannedAt = millis();
    scanResult(id);
}

Mac* findPaired(const Mac& mac) {
    for (auto& peer : paired) if (equal(peer, mac)) return &peer;
    return nullptr;
}

unsigned long pollDelay(size_t index) {
    return peerState[index].running ? ACTIVE_POLL_MS : pollMinutes[index] * 60000UL;
}

bool hasChallenge(const PeerState& state) {
    return (state.challenge[0] || state.challenge[1]) &&
           millis() - state.challengeAt <= CHALLENGE_LIFETIME_MS;
}

bool startProbe(const Mac& mac, Operation operation, const char* id, unsigned long ttl, uint32_t duration = 0) {
    SensorPacket request = {};
    request.protocol = SENSOR_PROTOCOL;
    request.nonce = esp_random();
    request.type = SENSOR_REQUEST;
    if (operation == Operation::Start) {
        auto slot = findPaired(mac);
        if (!slot) return false;
        auto& state = peerState[slot - paired];
        if (!hasChallenge(state)) return false;
        request.type = SENSOR_PUMP_ON;
        request.boot = state.boot;
        request.duration = duration;
        memcpy(request.challenge, state.challenge, sizeof(request.challenge));
        state.challenge[0] = state.challenge[1] = 0;
    } else if (operation == Operation::Stop) {
        request.type = SENSOR_PUMP_OFF;
    }
    signPacket(request, ownMac.bytes, mac.bytes);
    esp_now_peer_info_t peer = {};
    memcpy(peer.peer_addr, mac.bytes, 6);
    peer.channel = SENSOR_CHANNEL;
    peer.ifidx = WIFI_IF_STA;
    if (esp_now_add_peer(&peer) != ESP_OK) return false;

    if (esp_now_send(mac.bytes, reinterpret_cast<const uint8_t*>(&request), sizeof(request)) != ESP_OK) {
        esp_now_del_peer(mac.bytes);
        return false;
    }
    probe = {};
    probe.active = true;
    probe.mac = mac;
    probe.nonce = request.nonce;
    probe.deadline = millis() + ttl;
    probe.operation = operation;
    if (id) strcpy(probe.id, id);
    return true;
}

void finishProbe(const Reply* reply, bool authenticated = false) {
    esp_now_del_peer(probe.mac.bytes);
    probe.active = false;
    if (probe.operation == Operation::Pair) {
        if (!reply) {
            pairResult(probe.id, probe.mac, "peer_timeout");
            return;
        }
        if (!findPaired(probe.mac)) {
            auto slot = findPaired(Mac{});
            if (!slot) {
                pairResult(probe.id, probe.mac, "peer_limit");
                return;
            }
            size_t index = slot - paired;
            if (pollMinutes[index] != DEFAULT_POLL_MIN) {
                uint16_t previous = pollMinutes[index];
                pollMinutes[index] = DEFAULT_POLL_MIN;
                if (settings.putBytes("poll_minutes", pollMinutes, sizeof(pollMinutes)) != sizeof(pollMinutes)) {
                    pollMinutes[index] = previous;
                    pairResult(probe.id, probe.mac, "poll_save_failed");
                    return;
                }
            }
            *slot = probe.mac;
            if (settings.putBytes("peers", paired, sizeof(paired)) != sizeof(paired)) {
                *slot = {};
                pairResult(probe.id, probe.mac, "peer_save_failed");
                return;
            }
        }
        pairResult(probe.id, probe.mac);
    }
    if (reply) {
        glob_last_reply = millis();
        auto slot = findPaired(reply->mac);
        bool rebootDuringPrime = false;
        if (slot) {
            auto& state = peerState[slot - paired];
            if (authenticated) {
                rebootDuringPrime = probe.operation == Operation::Prime && state.boot != reply->packet.boot;
                state.boot = reply->packet.boot;
                memcpy(state.challenge, reply->packet.challenge, sizeof(state.challenge));
                state.challengeAt = millis();
            }
            size_t index = slot - paired;
            if (authenticated) state.running = reply->packet.flags & PUMP_RUNNING;
            if (probe.operation != Operation::Prime || rebootDuringPrime) {
                state.pollAt = millis() + (probe.operation == Operation::Stop ? ACTIVE_POLL_MS : pollDelay(index));
            }
        }
        if (rebootDuringPrime && controlCount && controls[0].operation == Operation::Start &&
            equal(controls[0].mac, reply->mac)) {
            --controlCount;
            memmove(controls, controls + 1, controlCount * sizeof(Control));
        }
        if (probe.operation == Operation::Start || probe.operation == Operation::Stop) sendAck(*reply);
        else if (probe.operation != Operation::Prime || rebootDuringPrime) sendSample(*reply, authenticated);
    }
}

void queueControl(const Control& request) {
    size_t count = 0;
    for (size_t i = 0; i < controlCount; ++i) {
        const auto& pending = controls[i];
        if (elapsed(pending.deadline) ||
            (request.operation == Operation::Stop && equal(pending.mac, request.mac))) continue;
        controls[count++] = pending;
    }
    controlCount = count;
    if (controlCount == sizeof(controls) / sizeof(controls[0])) {
        if (request.operation != Operation::Stop) return;
        --controlCount;
    }
    if (request.operation == Operation::Stop) {
        if (probe.active && equal(probe.mac, request.mac) && probe.operation != Operation::Stop) finishProbe(nullptr);
        memmove(controls + 1, controls, controlCount * sizeof(Control));
        controls[0] = request;
        ++controlCount;
    } else {
        controls[controlCount++] = request;
    }
}

void unpair(const char* id, const Mac& mac) {
    const char* error = nullptr;
    auto slot = findPaired(mac);
    if (!ready) {
        error = "radio_error";
    } else if (slot) {
        auto& state = peerState[slot - paired];
        if (state.running) error = "stop_before_unpairing";
        for (size_t i = 0; i < controlCount; ++i) {
            if (equal(controls[i].mac, mac)) error = "master_busy";
        }
        if (probe.active && equal(probe.mac, mac) && probe.operation != Operation::Poll) {
            error = "master_busy";
        }
        if (!error) {
            *slot = {};
            if (settings.putBytes("peers", paired, sizeof(paired)) != sizeof(paired)) {
                *slot = mac;
                error = "peer_save_failed";
            } else {
                if (probe.active && equal(probe.mac, mac)) finishProbe(nullptr);
                state = {};
            }
        }
    }
    if (!error) candidateCount = 0;
    pairResult(id, mac, error, "espnow_unpair");
}

void command(const char* line) {
    char action[16], id[33], address[18] = {}, operation[16], extra;
    unsigned long ttl;
    unsigned long long duration;
    int fields = sscanf(line, "%15s %32[0-9a-f] %lu %17s %15s %llu %c",
                        action, id, &ttl, address, operation, &duration, &extra);
    if (fields < 3 || strlen(id) != 32 || ttl == 0 || ttl > 8000) return;
    bool scanning = fields == 3 && strcmp(action, "SCAN_ESPNOW") == 0;
    Mac mac;
    if (fields == 4 && strcmp(action, "UNPAIR_ESPNOW") == 0 && parseMac(address, mac)) {
        unpair(id, mac);
        return;
    }
    bool pairing = fields == 4 && strcmp(action, "PAIR_ESPNOW") == 0 && parseMac(address, mac);
    if (fields == 6 && strcmp(action, "CTRL_ESPNOW") == 0 && parseMac(address, mac)) {
        if (strcmp(operation, "SET_POLL") == 0) {
            auto slot = findPaired(mac);
            const char* error = nullptr;
            if (!ready) error = "radio_error";
            else if (!slot) error = "espnow_pair_required";
            else if (duration < 1 || duration > MAX_POLL_MIN) error = "invalid_poll_interval";
            else {
                size_t index = slot - paired;
                uint16_t previous = pollMinutes[index];
                pollMinutes[index] = static_cast<uint16_t>(duration);
                if (previous != pollMinutes[index] &&
                    settings.putBytes("poll_minutes", pollMinutes, sizeof(pollMinutes)) != sizeof(pollMinutes)) {
                    pollMinutes[index] = previous;
                    error = "poll_save_failed";
                } else if (previous != pollMinutes[index]) {
                    peerState[index].pollAt = millis() + pollDelay(index);
                }
            }
            pairResult(id, mac, error, "espnow_poll");
            return;
        }
        if (!ready || !findPaired(mac)) return;
        Control request = {};
        if (strcmp(operation, "PUMP_OFF") == 0 && duration == 0) request.operation = Operation::Stop;
        else if (strcmp(operation, "READ_SENSORS") == 0 && duration == 0) request.operation = Operation::Read;
        else if (strcmp(operation, "PUMP_ON") == 0 && duration >= 1 && duration <= MAX_PULSE_SECONDS) {
            request.operation = Operation::Start;
        } else return;
        request.mac = mac;
        request.deadline = millis() + ttl;
        request.duration = duration;
        strcpy(request.id, id);
        queueControl(request);
        return;
    }
    if (!scanning && !pairing) return;
    if (!ready || controlCount || (probe.active && probe.operation != Operation::Poll)) {
        const char* error = ready ? "master_busy" : "radio_error";
        if (scanning) scanResult(id, error);
        else pairResult(id, mac, error);
        return;
    }
    if (probe.active) finishProbe(nullptr);
    if (scanning) {
        scan(id);
        return;
    }
    for (size_t i = 0; i < candidateCount && millis() - scannedAt < SCAN_LIFETIME_MS; ++i) {
        if (!equal(candidates[i].mac, mac)) continue;
        if (!findPaired(mac) && !findPaired(Mac{})) pairResult(id, mac, "peer_limit");
        else if (!startProbe(mac, Operation::Pair, id, min(4000UL, ttl))) pairResult(id, mac, "radio_error");
        return;
    }
    pairResult(id, mac, "scan_required");
}

void readSerial() {
    static char line[128];
    static size_t length;
    static bool discard;
    for (int i = 0; i < 256 && Serial.available(); ++i) {
        char ch = Serial.read();
        if (ch == '\n') {
            if (!discard && length) {
                line[length] = '\0';
                command(line);
            }
            length = 0;
            discard = false;
        } else if (!discard && ch != '\r') {
            if (length < sizeof(line) - 1) line[length++] = ch;
            else discard = true;
        }
    }
}
}

bool espnow_ready() { return ready; }

void espnow_init() {
    snprintf(bootId, sizeof(bootId), "%08lx%08lx",
             static_cast<unsigned long>(esp_random()), static_cast<unsigned long>(esp_random()));
    if (!settings.begin("espnow", false)) return;
    if (settings.getBytesLength("peers") == sizeof(paired)) settings.getBytes("peers", paired, sizeof(paired));
    if (settings.getBytesLength("poll_minutes") == sizeof(pollMinutes)) {
        settings.getBytes("poll_minutes", pollMinutes, sizeof(pollMinutes));
    }
    for (auto& minutes : pollMinutes) {
        if (minutes < 1 || minutes > MAX_POLL_MIN) minutes = DEFAULT_POLL_MIN;
    }
    if (!WiFi.mode(WIFI_STA) || esp_wifi_set_channel(SENSOR_CHANNEL, WIFI_SECOND_CHAN_NONE) != ESP_OK) return;
    if (esp_read_mac(ownMac.bytes, ESP_MAC_WIFI_STA) != ESP_OK || empty(ownMac)) return;
    replies = xQueueCreate(10, sizeof(Reply));
    ready = replies && esp_now_init() == ESP_OK && esp_now_register_recv_cb(onReceive) == ESP_OK;
}

void espnow_process() {
    readSerial();
    if (!ready) return;
    Reply reply;
    if (probe.active && elapsed(probe.deadline)) finishProbe(nullptr);
    for (size_t i = 0; i < 10 && xQueueReceive(replies, &reply, 0) == pdTRUE; ++i) {
        if (!probe.active || !equal(probe.mac, reply.mac) || reply.packet.nonce != probe.nonce) continue;
        bool authenticated = authenticatedPacket(reply.packet, reply.mac.bytes, ownMac.bytes);
        if (!authenticated && (probe.operation == Operation::Start || probe.operation == Operation::Stop)) continue;
        finishProbe(&reply, authenticated);
    }
    if (probe.active) return;
    while (controlCount) {
        Control request = controls[0];
        auto slot = findPaired(request.mac);
        if (!elapsed(request.deadline) && request.operation == Operation::Start && slot) {
            auto& state = peerState[slot - paired];
            if (!hasChallenge(state) &&
                startProbe(request.mac, Operation::Prime, nullptr, min(300UL, request.deadline - millis()))) return;
            state.running = true;
            state.pollAt = millis() + ACTIVE_POLL_MS;
        }
        --controlCount;
        memmove(controls, controls + 1, controlCount * sizeof(Control));
        if (!elapsed(request.deadline) &&
            startProbe(request.mac, request.operation, request.id,
                       min(300UL, request.deadline - millis()), request.duration)) return;
    }
    for (size_t i = 0; i < MAX_PEERS; ++i) {
        size_t index = pollIndex;
        pollIndex = (pollIndex + 1) % MAX_PEERS;
        if (empty(paired[index]) || !elapsed(peerState[index].pollAt)) continue;
        peerState[index].pollAt = millis() + pollDelay(index);
        if (startProbe(paired[index], Operation::Poll, nullptr, 250)) return;
    }
}
