"""Local ESP-NOW discovery, telemetry and irrigation zone routing."""
import threading
import time
from copy import deepcopy

from gateway.protocol import (
    DEFAULT_ESPNOW_INTERVAL_MIN, MAX_ESPNOW_INTERVAL_MIN, boolean, command,
    ident, now_ms, number, station_mac, strict_int,
)

ZONE_RPC = {
    'stopEspNow': ('setMode', {'mode': 'OFF'}),
    'emergencyStopEspNow': ('emergencyStop', {}),
    'resetEspNowSafety': ('resetSafety', {}),
    'readEspNowSensors': ('readSensors', {}),
    'pumpEspNow': ('setPumpTime', None),
}
PRIORITY_RPC = ('stopEspNow', 'emergencyStopEspNow')


class Discovery:
    def __init__(self, core, store):
        self.core = core
        self.store = store
        self.simulation = core.cfg.get('simulation_only', False)
        self.destination = 'local-espnow-demo' if self.simulation else 'local-espnow'
        coreiot = core.cfg.get('platforms', {}).get('coreiot', {})
        self.coreiot_destination = None
        if coreiot.get('enabled') and coreiot.get('espnow_gateway_enabled'):
            self.coreiot_destination = 'coreiot-espnow-demo' if self.simulation else 'coreiot-espnow'
        self.changed = threading.Condition(core.lock)
        self.pending = None
        self.candidates = []
        self.scanned = None
        self.latest = {}
        self.latencies = {}
        core.espnow_latency = self._record_latency
        self.last_periodic_sample = {}
        self.intervals = {}
        self.zones = {spec['espnow_mac']: spec['node_id'] for spec in core.cfg.get('zones', [])
                      if spec.get('espnow_mac')}
        self.zone_template = next((spec for spec in core.cfg.get('zones', [])
                                   if spec['node_id'] == core.cfg.get('espnow_auto_zone_template')), None)
        for mac in store.espnow_peers(self.destination):
            self._assign_zone(mac)
        with store.tx() as db:
            for mac in store.espnow_peers(self.destination):
                row = db.execute('SELECT value FROM meta WHERE key=?', (self._interval_key(mac),)).fetchone()
                if row:
                    self.intervals[mac] = int(row[0])
            for mac,node in self.zones.items():
                self._set_sensor_interval(mac)
                if db.execute('SELECT 1 FROM meta WHERE key=?', (self._hidden_key(mac),)).fetchone():
                    core.zones[node].automation_paused = True

    def _assign_zone(self, mac):
        if not self.zone_template or mac in self.zones:
            return
        node = 'esp32_' + mac.replace(':', '').lower()
        spec = deepcopy(self.zone_template)
        spec.update(node_id=node, zone_id=node, espnow_mac=mac, commissioned=True)
        self.core.add_zone(spec, dynamic=True)
        self.zones[mac] = node
        self._set_sensor_interval(mac)

    def _interval_key(self, mac):
        return f'poll_interval:{self.destination}:{mac}'

    def _record_latency(self, mac, operation, milliseconds, stamp):
        readings = self.latencies.setdefault(mac, {})
        readings[f'{operation}_latency_ms'] = milliseconds
        payload = {'mac': mac, 'ts': stamp, 'values': {'rpc_latency_ms': milliseconds}}
        self.store.enqueue(self.destination, 'espnow_master', 'rpc_latency', payload, priority=2)
        if self.coreiot_destination:
            self.store.enqueue(self.coreiot_destination, 'espnow_master', 'rpc_latency', payload, priority=2)

    def _set_sensor_interval(self, mac):
        node = self.zones.get(mac)
        if node:
            zone = self.core.zones[node]
            minutes = self.intervals.get(mac, DEFAULT_ESPNOW_INTERVAL_MIN)
            zone.spec = {**zone.spec, 'sensor_interval_sec': minutes * 60}

    def _hidden_key(self, mac):
        return f'hidden_card:{self.destination}:{mac}'

    def _set_hidden(self, mac, hidden):
        with self.store.tx() as db:
            if hidden:
                db.execute('INSERT OR IGNORE INTO meta VALUES(?,?)', (self._hidden_key(mac), '1'))
            else:
                db.execute('DELETE FROM meta WHERE key=?', (self._hidden_key(mac),))
        node = self.zones.get(mac)
        if node:
            zone = self.core.zones[node]
            zone.automation_paused = hidden
            if hidden:
                zone.mode = 'OFF'
                zone.remaining = 0

    def _zone_view(self, mac, *, diagnostics=False):
        node = self.zones.get(mac)
        if not node:
            return {'mode': 'OFF', 'commissioned': False}
        snapshot = self.core._snapshot(node)
        keys = ('ai_status', 'ai_probability', 'irrigation_calculated_sec', 'irrigation_calculated_liters',
                'mode', 'commissioned', 'pump_state', 'pump_state_known', 'sensor_fresh', 'fault', 'node_online',
                'command_pending', 'emergency_stop', 'pump_source')
        zone = self.core.zones[node]
        view = {'node_id': node, **{key: snapshot[key] for key in keys},
                'max_timed_pump_duration_sec': snapshot['max_manual_pump_duration_sec'],
                'pump_time': zone.last_pump_time}
        if diagnostics:
            view.update(anomaly=zone.anomaly, ai_error=snapshot.get('ai_error', ''))
        return view

    def _session(self):
        if self.core.clock() - self.core.bridge_seen <= self.core.cfg['bridge_timeout_sec']:
            return self.core.session
        return None

    def _view(self):
        session = self._session()
        fresh = session is not None and self.scanned and (
            session == self.scanned[0] and time.monotonic() < self.scanned[1])
        peers = self.store.espnow_peers(self.destination)
        with self.store.tx() as db:
            hidden = {row[0] for row in db.execute('SELECT key FROM meta WHERE key LIKE ?', ('hidden_card:%',))}
        return {
            'ok': True, 'bridge_online': session is not None, 'simulation': self.simulation,
            'candidates': self.candidates if fresh else [],
            'peers': [
                {'mac': mac, 'interval_min': self.intervals.get(mac, DEFAULT_ESPNOW_INTERVAL_MIN),
                 **self.latest.get(mac, {}),
                 **self.latencies.get(mac, {}),
                 **(self._zone_view(mac, diagnostics=True) if mac in self.zones else {})}
                for mac in sorted(peers) if self._hidden_key(mac) not in hidden
            ],
        }

    def rpc(self, method, params, received=None):
        with self.changed:
            if method == 'getEspNowStatus':
                return self._view()
            if method in ('getEspNowPlantProfile', 'setEspNowPlantProfile'):
                mac = station_mac(params.get('mac'))
                if mac not in self.store.espnow_peers(self.destination):
                    return {'ok': False, 'error': 'espnow_pair_required'}
                node = self.zones.get(mac)
                if not node:
                    return {'ok': False, 'error': 'espnow_zone_required'}
                if method == 'setEspNowPlantProfile':
                    result = self.core.rpc(node, 'setPlantProfile', params, 'local', received=received)
                    if not result['ok']:
                        return {'ok': False, 'error': result['error']}
                result = self.core.rpc(node, 'getOptions', {}, 'local', received=received)
                return {key: result[key] for key in ('ok', 'options', 'revision', 'profile', 'combinations')}
            if method == 'hideEspNowCard':
                mac = station_mac(params.get('mac'))
                if mac not in self.store.espnow_peers(self.destination):
                    return {'ok': False, 'error': 'espnow_pair_required'}
                node = self.zones.get(mac)
                if node:
                    zone = self.core.zones[node]
                    if zone.pump or zone.pending:
                        return {'ok': False, 'error': 'stop_before_hiding'}
                self._set_hidden(mac, True)
                return self._view()
            if method in ZONE_RPC:
                mac = station_mac(params.get('mac'))
                node = self.zones.get(mac)
                if not node:
                    return {'ok': False, 'error': 'espnow_zone_required'}
                if method not in PRIORITY_RPC and mac not in self.store.espnow_peers(self.destination):
                    return {'ok': False, 'error': 'espnow_pair_required'}
                zone_method, args = ZONE_RPC[method]
                if args is None:
                    args = {'pump_time': params.get('pump_time')}
                result = self.core.rpc(node, zone_method, args, 'local', received=received)
                if method == 'readEspNowSensors' and result['ok']:
                    if result.get('telemetry_status') != 'updated':
                        return {'ok': False, 'error': 'sensor_update_failed'}
                    return {**self._view(), 'status': 'sensor_updated'}
                return self._view() if result['ok'] else result
            if method not in ('scanEspNow', 'pairEspNow', 'setEspNowPollInterval', 'unpairEspNow'):
                return {'ok': False, 'error': 'unsupported_method'}
            session = self._session()
            if not session:
                return {'ok': False, 'error': 'bridge_offline'}
            if self.pending:
                return {'ok': False, 'error': 'discovery_busy'}

            mac = None
            args = {}
            response_type = 'espnow_scan'
            action = 'SCAN_ESPNOW'
            paused_zone = None
            if method == 'unpairEspNow':
                mac = station_mac(params.get('mac'))
                if mac not in self.store.espnow_peers(self.destination):
                    return {'ok': False, 'error': 'espnow_pair_required'}
                node = self.zones.get(mac)
                if node:
                    paused_zone = self.core.zones[node]
                    if paused_zone.pump is not False or paused_zone.pending:
                        return {'ok': False, 'error': 'stop_before_unpairing'}
                args = {'mac': mac}
                response_type = 'espnow_unpair'
                action = 'UNPAIR_ESPNOW'
            if method == 'setEspNowPollInterval':
                mac = station_mac(params.get('mac'))
                if mac not in self.store.espnow_peers(self.destination):
                    return {'ok': False, 'error': 'espnow_pair_required'}
                args = {'mac': mac, 'interval_min': strict_int(params.get('interval_min'), 1, MAX_ESPNOW_INTERVAL_MIN)}
                response_type = 'espnow_poll'
                action = 'SET_POLL'
            if method == 'pairEspNow':
                mac = station_mac(params.get('mac'))
                if not any(candidate['mac'] == mac for candidate in self._view()['candidates']):
                    return {'ok': False, 'error': 'scan_required'}
                args['mac'] = mac
                response_type = 'espnow_pair'
                action = 'PAIR_ESPNOW'
            if method == 'scanEspNow':
                self.scanned = None
            request = command('espnow_master', action, session, ttl_ms=8000, **args)
            pending = {'id': request['command_id'], 'session': session, 'mac': mac, 'result': None,
                       'type': response_type, 'interval_min': args.get('interval_min')}
            self.pending = pending
            if paused_zone is not None:
                was_paused = paused_zone.automation_paused
                paused_zone.automation_paused = True
            try:
                if not self.core.send(request):
                    return {'ok': False, 'error': 'bridge_send_failed'}
                deadline = time.monotonic() + 9
                while pending['result'] is None and self._session() == session:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        break
                    self.changed.wait(min(remaining, 0.25))
                if pending['result'] is not None:
                    return pending['result']
                return {'ok': False, 'error': 'master_timeout' if self._session() == session else 'bridge_offline'}
            finally:
                self.pending = None
                if paused_zone is not None and (not pending['result'] or not pending['result']['ok']):
                    paused_zone.automation_paused = was_paused

    def _receive_sample(self, envelope, data):
        mac = station_mac(data['mac'])
        if mac not in self.store.espnow_peers(self.destination):
            return
        boot = ident(data['boot_id'])
        seq = strict_int(data['seq'], 0, 2**53 - 1)
        common = {'version': 1, 'node_id': self.zones.get(mac), 'boot_id': boot, 'seq': seq}
        authenticated = data.get('authenticated') is True
        if data['type'] == 'espnow_ack':
            if authenticated and mac in self.zones:
                frame = {**common, 'type': 'ack', 'command_id': ident(data['command_id']),
                         'success': boolean(data['success']), 'pump_state': boolean(data['pump_state'])}
                self.core.receive({**envelope, 'frame': frame}, espnow=True)
            return

        values = {}
        for key, lo, hi in (('soil_moisture', 0, 100), ('temperature', -40, 85), ('air_humidity', 0, 100)):
            if data.get(key) is not None:
                values[key] = number(data[key], lo, hi)
        read_result = None
        if authenticated and mac in self.zones:
            pump_state = boolean(data['pump_state'])
            if len(values) == 3:
                frame = {**common, 'type': 'telemetry', 'data': {**values, 'pump_state': pump_state}}
            else:
                missing = [key for key in ('soil_moisture', 'temperature', 'air_humidity') if key not in values]
                frame = {**common, 'type': 'heartbeat', 'pump_state': pump_state, 'missing_sensors': missing}
                if 'soil_moisture' in values:
                    frame['soil_moisture'] = values['soil_moisture']
            if 'request_id' in data:
                frame['request_id'] = ident(data['request_id'])
            read_result = self.core.receive({**envelope, 'frame': frame}, espnow=True)
        stamp = envelope['ts']
        if 'soil_moisture' not in values:
            return
        previous = self.latest.get(mac)
        last_periodic = self.last_periodic_sample.get(mac)
        minutes = self.intervals.get(mac, DEFAULT_ESPNOW_INTERVAL_MIN)
        periodic_due = last_periodic is None or stamp >= last_periodic + minutes * 60_000
        publish = (read_result is not None or periodic_due) and (previous is None or stamp >= previous['sample_ts'])
        priority = 2 if read_result is not None else 0
        published = self.store.enqueue_espnow(
            self.destination, mac, boot, seq, stamp,
            {**values, 'espnow_mac': mac, **self._zone_view(mac), 'radio_authenticated': authenticated},
            extra_destination=self.coreiot_destination, publish=publish, priority=priority
        )
        if not (published and publish):
            return
        node = self.zones.get(mac)
        if node:
            self.core.display_samples[node] = {
                **values, 'sample_ts': stamp, 'authenticated': authenticated,
                'session': envelope['session'], 'received': self.core.clock()
            }
            self.core._telemetry(node, {**self.core._snapshot(node), **values}, priority=priority, sample=True)
        self.latest[mac] = {'sample_ts': stamp, **values, 'radio_authenticated': authenticated}
        if periodic_due:
            self.last_periodic_sample[mac] = stamp
        if read_result is not None:
            # The RPC waiter acquires the same lock after the outbox and dashboard are updated.
            read_result['telemetry_status'] = 'updated'

    def receive(self, envelope):
        with self.changed:
            session = self._session()
            stamp = envelope['ts']
            if not session or envelope['session'] != session:
                return
            age = self.core.cfg['max_frame_age_sec'] * 1000
            if type(stamp) is not int or abs(now_ms() - stamp) > age:
                return
            data = envelope['frame']
            if type(data.get('version')) is not int or data['version'] != 1:
                raise ValueError('invalid discovery version')
            if data['type'] in ('espnow_sample', 'espnow_ack'):
                self._receive_sample(envelope, data)
                return

            pending = self.pending
            if not pending or pending['result'] is not None or pending['session'] != session or data['command_id'] != pending['id']:
                return
            mac = pending['mac']
            if data['type'] != pending['type']:
                return
            if mac and station_mac(data['mac']) != mac:
                return
            if not boolean(data['ok']):
                pending['result'] = {'ok': False, 'error': ident(data['error'])}
            else:
                if pending['type'] == 'espnow_unpair':
                    with self.store.tx() as db:
                        db.execute('DELETE FROM espnow_peers WHERE scope=? AND mac=?', (self.destination, mac))
                        db.execute('DELETE FROM espnow_latest WHERE scope=? AND mac=?', (self.destination, mac))
                        db.execute('DELETE FROM meta WHERE key=?', (self._interval_key(mac),))
                    for cache in (self.latest, self.last_periodic_sample, self.latencies, self.intervals):
                        cache.pop(mac, None)
                    node = self.zones.get(mac)
                    if node:
                        zone = self.core.zones[node]
                        zone.online = False
                        zone.mode = 'OFF'
                        zone.pump = None
                        zone.data = None
                        zone.sampled_ts = 0
                        zone.fault = 'awaiting_node'
                        zone.remaining = 0
                        zone.probability = None
                        zone.fresh_recovery_samples = 0
                        self.core.display_samples.pop(node, None)
                    self.scanned = None
                elif pending['type'] == 'espnow_poll':
                    minutes = pending['interval_min']
                    with self.store.tx() as db:
                        db.execute('INSERT OR REPLACE INTO meta VALUES(?,?)', (self._interval_key(mac), str(minutes)))
                    self.intervals[mac] = minutes
                    self._set_sensor_interval(mac)
                elif mac:
                    self.store.pair_espnow(self.destination, mac)
                    self._assign_zone(mac)
                    self._set_sensor_interval(mac)
                    self._set_hidden(mac, False)
                else:
                    peers = data['peers']
                    if not isinstance(peers, list) or len(peers) > 32:
                        raise ValueError('invalid ESP-NOW scan list')
                    candidates = {}
                    for peer in peers:
                        address = station_mac(peer['mac'])
                        rssi = strict_int(peer['rssi'], -127, 0)
                        candidates[address] = max(candidates.get(address, -127), rssi)
                    self.candidates = [{'mac': address, 'rssi': rssi} for address, rssi in
                                       sorted(candidates.items(), key=lambda item: (-item[1], item[0]))]
                    self.scanned = (session, time.monotonic() + 120)
                pending['result'] = self._view()
            self.changed.notify_all()
