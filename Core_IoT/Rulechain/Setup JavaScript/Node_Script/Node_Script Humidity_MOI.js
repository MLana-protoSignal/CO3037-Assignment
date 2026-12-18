if(msg.email !== undefined && msg.email !== null){
    metadata.ownerEmail = msg.email;
}
else{
    metadata.ownerEmail = "Unknown";
}

var newMeta = {
    "deviceName": metadata.deviceName,
    "ownerEmail": metadata.ownerEmail,
    "telemetry1": msg.humidity,
    "telemetry2": msg.MOI,
    "telemetryName1": "Humidity",
    "telemetryName2": "Soil moisture",
    "unit1": "%",
    "unit2": "%",
    "message": "HUMIDITY LOW AND SOIL MOISTURE LOW",
    "notifyDevice": "false"
};

var newMsgType = "POST_ATTRIBUTES_REQUEST";

return {
    msg: msg,
    metadata: newMeta,
    msgType: newMsgType
}