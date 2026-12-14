if(msg.email !== undefined && msg.email !== null){
    metadata.ownerEmail = msg.email;
}
else{
    metadata.ownerEmail = "Unknown";
}

var newMeta = {
    "deviceName": metadata.deviceName,
    "ownerEmail": metadata.ownerEmail,
    "telemetry1": msg.temperature,
    "telemetry2": msg.humidity,
    "telemetry3": msg.MOI,
    "telemetryName1": "Temperature",
    "telemetryName2": "Humidity",
    "telemetryName3": "Soil moisture",
    "unit1": "°C",
    "unit2": "%",
    "unit3": "%",
    "message": "ALL TELEMETRY EXCEED THRESHOLD",
    "notifyDevice": "false"
};

var newMsgType = "POST_ATTRIBUTES_REQUEST";

return {
    msg: msg,
    metadata: newMeta,
    msgType: newMsgType
}