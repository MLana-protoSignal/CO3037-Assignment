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
    thresholdTemperature: 35,
    temperature: metadata.telemetry1,
    unitTemperature: metadata.unit1,
    thresholdHumidity: 40,
    humidity: metadata.telemetry2,
    unitHumidity: metadata.unit2,
    thresholdMOI: 40,
    MOI: metadata.telemetry3,
    unitMOI: metadata.unit3
};

return details;