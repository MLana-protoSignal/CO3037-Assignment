import json
import random
import time
 
import paho.mqtt.client as mqtt
 
BROKER = "app.coreiot.io"
PORT = 1883
ACCESS_TOKEN = "PUT_YOUR_TOKEN_HERE"   # Manage credentials
EMAIL = "your.email@hcmut.edu.vn"

def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code == 0:
        print("Connected to CoreIOT")
        client.subscribe("v1/devices/me/rpc/request/+")
    else:
        print("Connection failed:", reason_code)


client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="PYTHON_DEVICE")
client.username_pw_set(ACCESS_TOKEN)           # token = username
client.on_connect = on_connect
client.connect(BROKER, PORT, keepalive=60)
client.loop_start()
 
try:
    # Error Telemetry
    data = {"email": EMAIL,
            "temperature": 12,
            "humidity": 80}
    client.publish("v1/devices/me/telemetry", json.dumps(data), qos=1)
    print("Sent:", data)
    time.sleep(10)

    # Temperature
    data = {"email": EMAIL,
            "temperature": 36,
            "humidity": 80,
            "MOI": 80}
    client.publish("v1/devices/me/telemetry", json.dumps(data), qos=1)
    print("Sent:", data)
    time.sleep(10)

    # Humidity
    data = {"email": EMAIL,
            "temperature": 12,
            "humidity": 30,
            "MOI": 80}
    client.publish("v1/devices/me/telemetry", json.dumps(data), qos=1)
    print("Sent:", data)
    time.sleep(10)

    # MOI
    data = {"email": EMAIL,
            "temperature": 12,
            "humidity": 80,
            "MOI": 30}
    client.publish("v1/devices/me/telemetry", json.dumps(data), qos=1)
    print("Sent:", data)
    time.sleep(10)

    # Temperature_Humidity
    data = {"email": EMAIL,
            "temperature": 36,
            "humidity": 30,
            "MOI": 80}
    client.publish("v1/devices/me/telemetry", json.dumps(data), qos=1)
    print("Sent:", data)
    time.sleep(10)

    # Temperature_MOI
    data = {"email": EMAIL,
            "temperature": 36,
            "humidity": 80,
            "MOI": 30}
    client.publish("v1/devices/me/telemetry", json.dumps(data), qos=1)
    print("Sent:", data)
    time.sleep(10)

    # Humidity_MOI
    data = {"email": EMAIL,
            "temperature": 12,
            "humidity": 30,
            "MOI": 30}
    client.publish("v1/devices/me/telemetry", json.dumps(data), qos=1)
    print("Sent:", data)
    time.sleep(10)

    # All
    data = {"email": EMAIL,
            "temperature": 36,
            "humidity": 30,
            "MOI": 30}
    client.publish("v1/devices/me/telemetry", json.dumps(data), qos=1)
    print("Sent:", data)
    time.sleep(10)

    # Clear all alarm
    data = {"email": EMAIL,
            "temperature": 35,
            "humidity": 40,
            "MOI": 40}
    client.publish("v1/devices/me/telemetry", json.dumps(data), qos=1)
    print("Sent:", data)
    time.sleep(10)

except KeyboardInterrupt:
    print("Stopping...")
finally:
    client.loop_stop()
    client.disconnect()
