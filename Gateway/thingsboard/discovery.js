self.onInit = function () {
  var ctx = self.ctx;
  var scope = ctx.$scope;
  var subscriptions = [];
  var active = 0;
  var destroyed = false;
  var labels = {
    bridge_offline: 'Chưa có kết nối đến Master.',
    bridge_send_failed: 'Gửi lệnh đến Master thất bại.',
    discovery_busy: 'Master đang xử lý một yêu cầu khác.',
    master_timeout: 'Master chưa phản hồi trong thời gian chờ.',
    scan_failed: 'Master không quét được kênh ESP-NOW.',
    scan_required: 'Hãy quét lại rồi chọn MAC.',
    mac_not_found_after_rescan: 'Master không tìm thấy MAC này khi quét lại.',
    peer_timeout: 'Node không phản hồi qua ESP-NOW.',
    peer_limit: 'Danh sách ghép nối của Master đã đầy.',
    peer_save_failed: 'Master không lưu được MAC đã ghép.',
    radio_error: 'Master không thiết lập được kết nối ESP-NOW.',
    master_busy: 'Master đang xử lý một thao tác khác.',
    espnow_pair_required: 'Hãy ghép nối Sub-Node trước.',
    espnow_zone_required: 'MAC này chưa được gán cho vùng tưới.',
    stop_before_unpairing: 'Hãy dừng bơm và đợi xác nhận OFF trước khi hủy ghép nối.',
    read_timeout: 'Chưa nhận được bộ số đo hợp lệ trong thời gian chờ.',
    sensor_update_failed: 'Đã đọc cảm biến nhưng chưa cập nhật được telemetry.',
    ai_or_input_invalid: 'Chưa có bộ số đo phù hợp để AI tính nhu cầu tưới.',
    unknown_profile_or_ai_not_ready: 'Tổ hợp đã chọn không được mô hình hiện tại hỗ trợ hoặc mô hình chưa sẵn sàng.',
    revision_conflict: 'Hồ sơ đã thay đổi. Hãy nạp lại cấu hình trước khi lưu.',
    pump_not_confirmed_off: 'Chưa xác nhận bơm đã tắt.',
    pump_time_exceeds_limit: 'Thời gian tưới vượt giới hạn của vùng.',
    hourly_limit: 'Vùng đã hết hạn mức tưới theo giờ.',
    pump_busy_auto: 'Bơm đang chạy hoặc đợi xác nhận lệnh tưới của ML.',
    stop_before_hiding: 'Hãy chọn OFF và đợi lệnh dừng hoàn tất trước khi xóa ô.'
  };
  scope.candidates = [];
  scope.peers = [];
  scope.durations = {};
  scope.intervals = {};
  scope.plantProfiles = {};
  scope.mqtt = {client_id: '', username: '', password: ''};
  scope.report = null;
  scope.reportEmail = '';
  scope.selectedMac = '';
  scope.message = '';
  scope.busy = false;
  scope.sampleTime = function (timestamp) {
    return new Date(timestamp).toLocaleString(undefined, {
      year: 'numeric', month: 'numeric', day: 'numeric',
      hour: 'numeric', minute: '2-digit', second: '2-digit', fractionalSecondDigits: 3
    });
  };
  scope.trackPeer = function (_, peer) { return peer.mac; };

  scope.aiDetail = function (peer) {
    var status = peer.ai_status;
    if (status === 'TRAINING') return 'Mô hình đang huấn luyện.';
    if (status === 'FAILED') return peer.ai_error || 'Huấn luyện mô hình thất bại.';
    if (status === 'NOT_READY') return 'Mô hình chưa sẵn sàng.';
    var detail = peer.anomaly || '';
    if (detail === 'unknown crop/soil/stage combination') {
      return 'Mô hình không hỗ trợ tổ hợp cây, loại đất và giai đoạn đang lưu.';
    }
    if (detail === 'AI not ready') return 'Mô hình chưa sẵn sàng.';
    return detail
      .replace('sensor outside training range: ', 'Ngoài khoảng huấn luyện (giá trị [min, max]): ')
      .replace('missing sensor values: ', 'Thiếu số đo: ')
      .replace(/\b(MOI|soil_moisture|temp|temperature|humidity|air_humidity)\b/g, function (key) {
        return {
          MOI: 'độ ẩm đất (%)', soil_moisture: 'độ ẩm đất (%)',
          temp: 'nhiệt độ (°C)', temperature: 'nhiệt độ (°C)',
          humidity: 'độ ẩm không khí (%)', air_humidity: 'độ ẩm không khí (%)'
        }[key];
      });
  };

  function isStop(method) {
    return method === 'stopEspNow' || method === 'emergencyStopEspNow';
  }

  scope.canStart = function (peer) {
    var seconds = scope.durations[peer.mac];
    return !scope.busy && scope.bridgeOnline && peer.node_online && peer.commissioned &&
      peer.sensor_fresh && peer.pump_state_known && !peer.pump_state && !peer.command_pending &&
      !peer.emergency_stop && peer.fault === 'NONE' &&
      Number.isInteger(seconds) && seconds > 0 && seconds <= peer.max_timed_pump_duration_sec;
  };

  function send(method, params, pendingMessage, quiet) {
    if (destroyed || (scope.busy && !isStop(method))) return;
    if (!ctx.controlApi || typeof ctx.controlApi.sendTwoWayCommand !== 'function') {
      scope.message = 'Chưa có thiết bị Gateway đích cho widget.';
      ctx.detectChanges();
      return;
    }
    scope.busy = ++active > 0;
    if (!quiet) scope.message = pendingMessage;
    if (method === 'scanEspNow') {
      scope.candidates = [];
      scope.selectedMac = '';
    }
    ctx.detectChanges();
    var words = crypto.getRandomValues(new Uint32Array(4));
    params.issued_at_ms = Date.now();
    params.nonce = Array.from(words).map(function (word) { return word.toString(16).padStart(8, '0'); }).join('');
    var subscription = ctx.controlApi.sendTwoWayCommand(method, params, 15000).subscribe(function (reply) {
      if (destroyed) return;
      if (typeof reply === 'string') {
        try { reply = JSON.parse(reply); } catch (_) { reply = null; }
      }
      if (ctx.controlApi.completedCommand) ctx.controlApi.completedCommand();
      if (reply && reply.ok && Object.prototype.hasOwnProperty.call(reply, 'email')) {
        scope.report = reply;
        scope.reportEmail = reply.email;
        scope.message = reply.email ? 'Đã lưu địa chỉ nhận báo cáo.' : 'Báo cáo email đã tắt.';
      } else if (reply && reply.ok && reply.profile) {
        scope.plantProfiles[params.mac] = {
          values: reply.profile, combinations: reply.combinations || [], revision: reply.revision
        };
        scope.filterPlantOptions(scope.plantProfiles[params.mac]);
        scope.message = (method === 'setEspNowPlantProfile' ? 'Đã lưu' : 'Đã nạp') +
          ' hồ sơ cây trồng cho ' + params.mac + '.';
      } else if (reply && reply.ok && reply.mqtt_saved) {
        scope.message = 'Đã lưu cấu hình MQTT. Gateway đang kết nối lại CoreIoT.';
      } else if (reply && reply.ok) {
        scope.bridgeOnline = reply.bridge_online;
        scope.simulation = reply.simulation;
        scope.candidates = reply.candidates;
        scope.peers = reply.peers;
        scope.peers.forEach(function (peer) {
          if (!(peer.mac in scope.intervals) || (method === 'setEspNowPollInterval' && peer.mac === params.mac)) {
            scope.intervals[peer.mac] = peer.interval_min;
          }
          if (peer.node_id && !(peer.mac in scope.durations)) {
            scope.durations[peer.mac] = Math.min(5, peer.max_timed_pump_duration_sec);
          }
        });
        if (!scope.candidates.some(function (peer) { return peer.mac === scope.selectedMac; })) {
          scope.selectedMac = '';
        }
        if (method === 'scanEspNow') {
          scope.message = reply.candidates.length ? 'Đã tìm thấy ' + reply.candidates.length + ' MAC.' : 'Không tìm thấy Sub-Node.';
        } else if (method === 'pairEspNow') {
          scope.message = 'Đã ghép ' + params.mac + '. ThingsBoard sẽ tạo thiết bị khi nhận mẫu hợp lệ.';
        } else if (method === 'setEspNowPollInterval') {
          scope.message = 'Đã lưu chu kỳ đọc và cập nhật số đo ' + params.interval_min + ' phút cho ' + params.mac + '.';
        } else if (method === 'readEspNowSensors' && reply.status === 'sensor_updated') {
          scope.message = 'Đã đọc cảm biến và cập nhật thành công cho ' + params.mac + '.';
        } else if (method === 'pumpEspNow') {
          scope.message = 'Đã gửi lệnh bật ' + params.pump_time + ' giây tới ' + params.mac + '. Đang chờ xác nhận.';
        } else if (method === 'stopEspNow') {
          scope.message = 'Đã yêu cầu OFF cho ' + params.mac + '.';
        } else if (method === 'emergencyStopEspNow') {
          scope.message = 'Đã yêu cầu dừng khẩn cho ' + params.mac + '.';
        } else if (method === 'hideEspNowCard') {
          scope.message = 'Đã xóa ô ' + params.mac + ' khỏi dashboard.';
        } else if (method === 'unpairEspNow') {
          delete scope.intervals[params.mac];
          delete scope.durations[params.mac];
          delete scope.plantProfiles[params.mac];
          scope.message = 'Đã hủy ghép nối ' + params.mac + '. Bấm Tìm node để ghép lại.';
        } else if (method === 'resetEspNowSafety') {
          scope.message = 'Đã xóa lỗi và giữ OFF cho ' + params.mac + '.';
        } else if (!quiet) {
          scope.message = 'Đã cập nhật trạng thái.';
        }
      } else {
        var error = reply && reply.error;
        if (error === 'bridge_offline') scope.bridgeOnline = false;
        scope.message = labels[error] || 'Gateway trả về lỗi' + (error ? ' (' + error + ').' : '.');
      }
      scope.busy = --active > 0;
      ctx.detectChanges();
    }, function () {
      if (destroyed) return;
      scope.busy = --active > 0;
      scope.bridgeOnline = false;
      scope.message = 'ThingsBoard chưa nhận được phản hồi từ gateway.';
      ctx.detectChanges();
    });
    subscriptions = subscriptions.filter(function (sub) { return !sub.closed; });
    subscriptions.push(subscription);
  }

  scope.scan = function () { send('scanEspNow', {}, 'Đang tìm Sub-Node…', false); };
  scope.refresh = function () { send('getEspNowStatus', {}, 'Đang cập nhật trạng thái…', false); };
  scope.pair = function () {
    if (scope.selectedMac) {
      send('pairEspNow', {mac: scope.selectedMac}, 'Đang xác minh qua ESP-NOW…', false);
    }
  };
  scope.setZone = function (method, mac) {
    var message = 'Đang cập nhật vùng tưới…';
    if (isStop(method)) message = 'Đang gửi lệnh dừng…';
    if (method === 'readEspNowSensors') message = 'Đang đọc cảm biến của ' + mac + '…';
    send(method, {mac: mac}, message, false);
  };
  scope.startPump = function (peer) {
    if (!scope.canStart(peer)) return;
    var seconds = scope.durations[peer.mac];
    if (confirm('Bật bơm cho ' + peer.mac + ' trong ' + seconds + ' giây?')) {
      send('pumpEspNow', {mac: peer.mac, pump_time: seconds}, 'Đang gửi lệnh bật bơm…', false);
    }
  };
  scope.hideCard = function (mac) {
    if (confirm('Xóa ô ' + mac + ' khỏi dashboard? Ghép lại MAC để hiện lại ô.')) {
      send('hideEspNowCard', {mac: mac}, 'Đang xóa ô…', false);
    }
  };
  scope.unpairNode = function (mac) {
    if (confirm('Hủy ghép nối ' + mac + '? Bạn sẽ cần quét và ghép lại MAC này.')) {
      send('unpairEspNow', {mac: mac}, 'Đang hủy ghép nối…', false);
    }
  };
  scope.emailReport = function (method) {
    send(method, {email: scope.reportEmail}, 'Đang cập nhật đăng ký…', false);
  };
  scope.canSaveInterval = function (mac) {
    var minutes = scope.intervals[mac];
    return !scope.busy && scope.bridgeOnline && Number.isInteger(minutes) && minutes >= 1 && minutes <= 1440;
  };
  scope.saveInterval = function (mac) {
    if (!scope.canSaveInterval(mac)) return;
    send('setEspNowPollInterval', {mac: mac, interval_min: scope.intervals[mac]}, 'Đang gửi chu kỳ đến Master…', false);
  };
  scope.loadPlantProfile = function (mac) {
    send('getEspNowPlantProfile', {mac: mac}, 'Đang tải hồ sơ cây trồng…', false);
  };
  scope.filterPlantOptions = function (plant) {
    var values = plant.values;
    plant.crops = Array.from(new Set(plant.combinations.map(function (row) { return row[0]; })));
    if (!plant.crops.includes(values['crop ID'])) values['crop ID'] = '';
    var cropRows = plant.combinations.filter(function (row) { return row[0] === values['crop ID']; });
    plant.soils = Array.from(new Set(cropRows.map(function (row) { return row[1]; })));
    if (!plant.soils.includes(values.soil_type)) values.soil_type = '';
    plant.stages = cropRows.filter(function (row) { return row[1] === values.soil_type; })
      .map(function (row) { return row[2]; });
    if (!plant.stages.includes(values['Seedling Stage'])) values['Seedling Stage'] = '';
  };
  scope.savePlantProfile = function (mac) {
    var profile = scope.plantProfiles[mac];
    if (!profile.stages.includes(profile.values['Seedling Stage'])) return;
    send('setEspNowPlantProfile', Object.assign({mac: mac, revision: profile.revision}, profile.values),
      'Đang lưu hồ sơ cây trồng…', false);
  };
  scope.saveMqtt = function () {
    if (scope.busy || !scope.mqtt.username.trim() || !scope.mqtt.password) return;
    var credentials = Object.assign({}, scope.mqtt);
    scope.mqtt.password = '';
    send('setCoreIoTMqtt', credentials, 'Đang lưu cấu hình MQTT…', false);
  };
  send('getEspNowStatus', {}, '', true);
  var timer = setInterval(function () { send('getEspNowStatus', {}, '', true); }, 5000);
  self.cleanupDiscovery = function () {
    destroyed = true;
    clearInterval(timer);
    subscriptions.forEach(function (sub) { sub.unsubscribe(); });
  };
};
self.onDestroy = function () { if (self.cleanupDiscovery) self.cleanupDiscovery(); };
self.typeParameters = function () { return {singleEntity: true, dataKeysOptional: true}; };
