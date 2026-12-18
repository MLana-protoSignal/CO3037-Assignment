var details = {};
var previous = {};
if (metadata.prevAlarmDetails) {
    previous = JSON.parse(metadata.prevAlarmDetails);
    //remove prevAlarmDetails from metadata
    delete metadata.prevAlarmDetails;
    //now metadata is the same as it comes IN this rule node
}

details = {
    alarmCode: metadata.message,
    threshold: 35,
    temperature: metadata.telemetry,
    unit: metadata.unit
};

return details;