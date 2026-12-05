#pragma once

#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <mbedtls/md.h>

#if __has_include("../../secrets/espnow_key.h")
#include "../../secrets/espnow_key.h"
#endif

constexpr uint8_t SENSOR_CHANNEL = 1;//tên kênh wifi dùng chugn 2 sensor
constexpr char SENSOR_SSID_PREFIX[] = "YoloSub-";
constexpr uint32_t SENSOR_PROTOCOL = 0x594F4C34;
constexpr uint8_t SENSOR_REQUEST = 1; //gửi yêu cầu đọc độ ẩm từ master
constexpr uint8_t SENSOR_REPLY = 2;
constexpr uint8_t SENSOR_PUMP_ON = 3;
constexpr uint8_t SENSOR_PUMP_OFF = 4;
constexpr uint8_t PUMP_RUNNING = 1;
constexpr uint8_t COMMAND_ACCEPTED = 2;
constexpr unsigned long CHALLENGE_LIFETIME_MS = 8000;
constexpr uint32_t MAX_PULSE_SECONDS = UINT32_MAX;

struct SensorPacket {
    uint32_t protocol;
    uint32_t nonce;
    uint32_t boot;
    uint32_t challenge[2];
    float moisture;
    uint8_t type;
    uint32_t duration;
    uint8_t flags;
    uint8_t reserved;
    uint8_t tag[16];
};
static_assert(sizeof(SensorPacket) == 52 && offsetof(SensorPacket, tag) == 34, "ESP-NOW packet layout");

inline bool packetTag(const SensorPacket& packet, const uint8_t* from, const uint8_t* to,
                      uint8_t (&digest)[32]) {
#ifdef ESPNOW_SHARED_KEY
    static_assert(sizeof(ESPNOW_SHARED_KEY) == 33, "ESP-NOW key must be 32 bytes");
    constexpr size_t payload = offsetof(SensorPacket, tag);
    uint8_t input[payload + 12];
    memcpy(input, &packet, payload);
    memcpy(input + payload, from, 6);
    memcpy(input + payload + 6, to, 6);
    return mbedtls_md_hmac(mbedtls_md_info_from_type(MBEDTLS_MD_SHA256),
                           reinterpret_cast<const uint8_t*>(ESPNOW_SHARED_KEY), 32,
                           input, sizeof(input), digest) == 0;
#else
    return false;
#endif
}

inline void signPacket(SensorPacket& packet, const uint8_t* from, const uint8_t* to) {
    uint8_t digest[32];
    if (packetTag(packet, from, to, digest)) memcpy(packet.tag, digest, sizeof(packet.tag));
}

inline bool authenticatedPacket(const SensorPacket& packet, const uint8_t* from, const uint8_t* to) {
    uint8_t digest[32];
    if (!packetTag(packet, from, to, digest)) return false;
    uint8_t difference = 0;
    for (size_t i = 0; i < sizeof(packet.tag); ++i) difference |= packet.tag[i] ^ digest[i];
    return difference == 0;
}
