#!/bin/sh
set -eu
umask 077
mkdir -p /run/broker
cp /input/server.crt /input/server.key /input/ca.crt /run/broker/
: "${MQTT_GATEWAY_PASSWORD:?missing password}" "${MQTT_BRIDGE_PASSWORD:?missing password}"
mosquitto_passwd -b -c /run/broker/passwd gateway "$MQTT_GATEWAY_PASSWORD"
mosquitto_passwd -b /run/broker/passwd bridge "$MQTT_BRIDGE_PASSWORD"
chown -R mosquitto:mosquitto /run/broker
unset MQTT_GATEWAY_PASSWORD MQTT_BRIDGE_PASSWORD
exec mosquitto -c /mosquitto/config/mosquitto.conf
