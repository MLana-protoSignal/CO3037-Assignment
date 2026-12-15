return msg.temperature !== undefined && msg.temperature !== null && !isNaN(Number(msg.temperature))
    && msg.humidity    !== undefined && msg.humidity    !== null && !isNaN(Number(msg.humidity))
    && msg.MOI         !== undefined && msg.MOI         !== null && !isNaN(Number(msg.MOI));