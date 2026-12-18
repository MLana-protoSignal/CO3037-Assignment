if(msg.email !== undefined && msg.email !== null){
    metadata.ownerEmail = msg.email;
}
else{
    metadata.ownerEmail = "Unknown";
}

var newMeta = {
    "deviceName": metadata.deviceName,
    "ownerEmail": metadata.ownerEmail,
    "telemetry": msg.humidity,
    "telemetryName": "Humidity",
    "unit": "%",
    "message": "HUMIDITY LOW",
    "notifyDevice": "false"
};

var newMsgType = "POST_ATTRIBUTES_REQUEST";

return {
    msg: msg,
    metadata: newMeta,
    msgType: newMsgType
}