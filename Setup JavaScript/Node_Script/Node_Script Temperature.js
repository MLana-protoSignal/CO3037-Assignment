if(msg.email !== undefined && msg.email !== null){
    metadata.ownerEmail = msg.email;
}
else{
    metadata.ownerEmail = "Unknown";
}

var newMeta = {
    "deviceName": metadata.deviceName,
    "ownerEmail": metadata.ownerEmail,
    "telemetry": msg.temperature,
    "telemetryName": "Temperature",
    "unit": "°C",
    "message": "TEMPERATURE HIGH",
    "notifyDevice": "false"
};

var newMsgType = "POST_ATTRIBUTES_REQUEST";

return {
    msg: msg,
    metadata: newMeta,
    msgType: newMsgType
}