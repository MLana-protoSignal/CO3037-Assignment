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
    "telemetryName1": "Temperature",
    "telemetryName2": "Humidity",
    "unit1": "°C",
    "unit2": "%",
    "message": "TEMPERATURE HIGH AND HUMIDITY LOW",
    "notifyDevice": "false"
};

var newMsgType = "POST_ATTRIBUTES_REQUEST";

return {
    msg: msg,
    metadata: newMeta,
    msgType: newMsgType
}