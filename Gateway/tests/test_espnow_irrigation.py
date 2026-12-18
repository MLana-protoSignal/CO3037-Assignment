from concurrent.futures import ThreadPoolExecutor
from queue import Queue

import pytest
import yaml

from gateway.config import load
from gateway.core import Gateway
from gateway.discovery import Discovery
from gateway.protocol import loads, now_ms, valid_command
from gateway.storage import Store
from serial_bridge.bridge import encode_command
from tests.test_gateway import Clock, FakeAI


def physical_config(path):
    cfg = load('config/gateway.yaml')
    for i, zone in enumerate(cfg['zones'], 1):
        zone['espnow_mac'] = f'02:00:00:00:00:{i:02x}'
        zone['commissioned'] = True
    path.write_text(yaml.safe_dump(cfg), encoding='utf-8')
    return cfg


def test_same_dht20_sample_drives_each_mac_independently(tmp_path):
    path = tmp_path/'gateway.yaml'
    physical_config(path)
    cfg = load(path)
    clock = Clock()
    store = Store(':memory:')
    commands = []
    predictions = []

    class AI(FakeAI):
        def predict(self, profile, data):
            predictions.append((profile.copy(), data.copy()))
            return super().predict(profile, data)

    def send(cmd):
        valid_command(cmd, 'bridge')
        commands.append(cmd)
        return True

    core = Gateway(cfg, store, AI(), send, ['local'], clock)
    discovery = Discovery(core, store)
    dry, wet = (zone['espnow_mac'] for zone in cfg['zones'])
    for mac in dry, wet:
        store.pair_espnow(discovery.destination, mac)

    def status():
        core.bridge_status({'session': 'bridge', 'ts': now_ms(), 'online': True, 'simulation': False})

    seq = 0

    def receive(mac, frame_type='espnow_sample', **fields):
        nonlocal seq
        seq += 1
        discovery.receive({'session': 'bridge', 'ts': now_ms(), 'frame': {
            'type': frame_type, 'version': 1, 'mac': mac, 'boot_id': 'power-on', 'seq': seq,
            'authenticated': True, 'pump_state': False, **fields,
        }})

    def acknowledge(cmd, pump=False):
        receive(cmd['mac'], 'espnow_ack', command_id=cmd['command_id'], success=True, pump_state=pump)

    def rpc(method, mac):
        return discovery.rpc(method, {'mac': mac})

    status()
    assert commands == []
    climate = {'temperature': 28.5, 'air_humidity': 63}
    receive(dry, soil_moisture=25, authenticated=False, **climate)
    readings = core.rpc('node_01', 'getStatus', {}, 'local')['display_sample']
    assert readings['temperature'] == 28.5 and readings['air_humidity'] == 63
    assert readings['soil_moisture'] == 25 and readings['authenticated'] is False
    assert readings['fresh'] and core.zones['node_01'].data is None
    assert core.rpc('node_01', 'setPumpTime', 5, 'coreiot')['error'] == 'offline'
    for mac, moisture in ((dry, 25), (wet, 75)):
        receive(mac, soil_moisture=moisture, **climate)
        cmd = commands.pop()
        assert cmd['mac'] == mac and cmd['action'] == 'PUMP_OFF'
        acknowledge(cmd)
    assert predictions[0][0] != predictions[1][0]
    assert all(data['temperature'] == 28.5 and data['air_humidity'] == 63 for _, data in predictions)

    clock.advance(125)
    status()
    receive(wet, soil_moisture=75, **climate)
    receive(dry, soil_moisture=25, **climate)
    assert len(commands) == 1
    start = commands.pop()
    assert start['action'] == 'PUMP_ON' and start['mac'] == dry
    assert core.zones['node_01'].last_pump_time == 0
    busy = {'ok': False, 'error': 'pump_busy_auto', 'status': 'pump_busy_auto'}
    assert core.rpc('node_01', 'setPumpTime', 7200, 'coreiot') == busy
    assert f"{dry} PUMP_ON {start['duration_sec']}".encode() in encode_command(start, 1000)
    acknowledge(start, pump=True)
    assert core.zones['node_01'].pump is True
    assert core.zones['node_01'].last_pump_time == start['duration_sec']
    assert core.rpc('node_01', 'setPumpTime', 7200, 'coreiot') == busy
    assert core.zones['node_02'].pump is False
    assert discovery.rpc('getEspNowStatus', {})['peers'][0]['irrigation_calculated_sec'] > 0

    zone = core.zones['node_01']
    original_deadline = zone.deadline
    receive(dry, soil_moisture=25, pump_state=True)
    assert zone.pump is True and not commands
    clock.advance(2)
    receive(dry, soil_moisture=25, pump_state=True, **climate)
    assert not zone.dht_missing_until and zone.deadline == original_deadline and not commands
    receive(dry, soil_moisture=25, pump_state=True)
    clock.advance(4)
    status()
    receive(dry, soil_moisture=25, pump_state=True)
    core.tick()
    assert not commands
    clock.advance(1)
    core.tick()
    assert core.zones['node_01'].mode == 'OFF'
    assert core.zones['node_01'].fault == 'stale_sensor'
    assert commands[-1]['mac'] == dry and commands[-1]['action'] == 'PUMP_OFF'
    assert core.zones['node_02'].mode == 'AUTO'
    assert rpc('stopEspNow', wet)['ok']
    assert commands[-1]['mac'] == wet and commands[-1]['action'] == 'PUMP_OFF'

    acknowledge(commands.pop())
    request = {'mac': wet, 'pump_time': 60}
    assert discovery.rpc('pumpEspNow', request)['ok']
    assert commands[-1]['mac'] == wet and commands[-1]['duration_sec'] == 60
    acknowledge(commands.pop(), pump=True)
    assert core.zones['node_02'].pump is True and core.zones['node_01'].mode == 'OFF'
    count = len(commands)
    receive(wet, soil_moisture=100, pump_state=True, **climate)
    assert len(commands) == count and core.zones['node_02'].pump_source == 'manual'
    receive(wet, pump_state=True, **climate)
    assert commands[-1]['mac'] == wet and commands[-1]['action'] == 'PUMP_OFF'
    assert core.zones['node_02'].fault == 'stale_sensor'
    assert rpc('emergencyStopEspNow', wet)['ok']
    assert commands[-1]['mac'] == wet and commands[-1]['action'] == 'PUMP_OFF'
    assert core.zones['node_02'].estop
    assert rpc('stopEspNow', '02:00:00:00:00:03')['error'] == 'espnow_zone_required'

    dry_stop = next(cmd for cmd in commands if cmd['mac'] == dry)
    acknowledge(dry_stop)
    hourly_limit = cfg['zones'][0]['max_pump_sec_per_hour']
    assert store.reserve('node_01', hourly_limit - start['duration_sec'], hourly_limit)
    clock.advance(125)
    status()
    receive(dry, soil_moisture=25, **climate)
    assert core.zones['node_01'].fault == 'stale_sensor'
    receive(dry, soil_moisture=25, **climate)
    assert core.zones['node_01'].fault == ''
    assert commands[-1]['mac'] == dry and commands[-1]['action'] == 'PUMP_ON'
    assert commands[-1]['duration_sec'] == cfg['zones'][0]['max_pump_duration_sec']


def test_mac_can_only_select_one_physical_zone(tmp_path):
    path = tmp_path/'gateway.yaml'
    cfg = physical_config(path)
    cfg['zones'][1]['espnow_mac'] = cfg['zones'][0]['espnow_mac']
    path.write_text(yaml.safe_dump(cfg), encoding='utf-8')
    with pytest.raises(ValueError, match='duplicate ESP-NOW MAC'):
        load(path)


def test_read_espnow_sensors_updates_dashboard_and_telemetry_before_next_period(tmp_path, monkeypatch):
    cfg = physical_config(tmp_path / 'gateway.yaml')
    store = Store(':memory:')
    reads = Queue()

    def send(command):
        if command['action'] == 'READ_SENSORS':
            reads.put(command)
        return True

    core = Gateway(cfg, store, FakeAI(), send, [], Clock())
    discovery = Discovery(core, store)
    mac = cfg['zones'][0]['espnow_mac']
    store.pair_espnow(discovery.destination, mac)
    stamp = now_ms()
    monkeypatch.setattr('gateway.core.now_ms', lambda: stamp)
    core.bridge_status({'session': 'bridge', 'ts': stamp, 'online': True, 'simulation': False})

    def receive(seq, soil, **extra):
        discovery.receive({'session': 'bridge', 'ts': stamp + seq, 'frame': {
            'version': 1, 'type': 'espnow_sample', 'mac': mac, 'boot_id': 'boot', 'seq': seq,
            'authenticated': True, 'pump_state': False, 'temperature': 28,
            'air_humidity': 65, 'soil_moisture': soil, **extra,
        }})

    receive(1, 55)
    zone = core.zones[cfg['zones'][0]['node_id']]
    discovery.receive({'session': 'bridge', 'ts': stamp + 2, 'frame': {
        'version': 1, 'type': 'espnow_ack', 'mac': mac, 'boot_id': 'boot', 'seq': 2,
        'authenticated': True, 'pump_state': False, 'success': True,
        'command_id': zone.pending['id'],
    }})
    zone.fault = 'stale_sensor'
    receive(3, 55)
    assert zone.fault == 'stale_sensor' and zone.fresh_recovery_samples == 1
    destinations = (discovery.destination, discovery.coreiot_destination)
    assert store.pending() == {dest: 1 for dest in destinations}
    with ThreadPoolExecutor() as executor:
        reply_future = executor.submit(discovery.rpc, 'readEspNowSensors', {'mac': mac})
        command = reads.get(timeout=2)
        receive(4, 54, request_id='unrelated-request')
        assert store.pending() == {dest: 1 for dest in destinations}
        assert zone.fault == 'stale_sensor' and zone.fresh_recovery_samples == 1
        receive(5, 53, request_id=command['command_id'])
        reply = reply_future.result(timeout=2)

    assert reply['ok'] and reply['status'] == 'sensor_updated'
    peer, = reply['peers']
    assert peer['mac'] == mac and peer['soil_moisture'] == 53 and peer['sample_ts'] == stamp + 5
    assert peer['fault'] == 'NONE'
    assert peer['read_latency_ms'] == 5
    assert discovery.last_periodic_sample[mac] == stamp + 1
    for dest in destinations:
        row = store.peek(dest, 'espnow_master')
        assert row['kind'] == 'rpc_latency' and loads(row['body'])['values'] == {'rpc_latency_ms': 5}
        store.ack(row['id'])
        row = store.peek(dest, 'espnow_master')
        assert row['priority'] == 2
        assert loads(row['body'])['values']['soil_moisture'] == 53
        store.ack(row['id'])

    assert discovery.rpc('pumpEspNow', {'mac': mac, 'pump_time': 10})['ok']
    discovery.receive({'session': 'bridge', 'ts': stamp + 80, 'frame': {
        'version': 1, 'type': 'espnow_ack', 'mac': mac, 'boot_id': 'boot', 'seq': 6,
        'authenticated': True, 'pump_state': True, 'success': True,
        'command_id': zone.pending['id'],
    }})
    peer, = discovery.rpc('getEspNowStatus', {})['peers']
    assert peer['pump_latency_ms'] == 80 and peer['read_latency_ms'] == 5
    for dest in destinations:
        assert loads(store.peek(dest, 'espnow_master')['body'])['values'] == {'rpc_latency_ms': 80}


def test_pair_assigns_zone_and_hiding_survives_restart():
    cfg = load('config/gateway.yaml')
    store = Store(':memory:')
    clock = Clock()
    mac = '02:00:00:AB:CD:01'

    def new_controller():
        def send(cmd):
            action = cmd['action']
            if action in ('SCAN_ESPNOW', 'PAIR_ESPNOW'):
                result = ({'type': 'espnow_scan', 'peers': [{'mac': mac, 'rssi': -40}]}
                          if action == 'SCAN_ESPNOW' else {'type': 'espnow_pair', 'mac': mac})
                discovery.receive({'session': 'bridge', 'ts': now_ms(), 'frame': {
                    'version': 1, 'ok': True, 'command_id': cmd['command_id'], **result
                }})
            return True

        core = Gateway(cfg, store, FakeAI(), send, [], clock)
        discovery = Discovery(core, store)
        core.bridge_status({'session': 'bridge', 'ts': now_ms(), 'online': True, 'simulation': False})
        return core, discovery

    core, discovery = new_controller()
    assert discovery.rpc('scanEspNow', {})['ok']
    peer, = discovery.rpc('pairEspNow', {'mac': mac})['peers']
    node = peer['node_id']
    assert node in core.dynamic_zones and peer['commissioned'] and peer['mode'] == 'OFF'
    assert discovery.rpc('pumpEspNow', {'mac': mac, 'pump_time': 5})['error'] == 'offline'
    core.zones[node].mode = 'AUTO'
    core.zones[node].pump = True
    assert discovery.rpc('unpairEspNow', {'mac': mac})['error'] == 'stop_before_unpairing'
    assert discovery.rpc('hideEspNowCard', {'mac': mac})['error'] == 'stop_before_hiding'
    core.zones[node].pump = False
    assert discovery.rpc('hideEspNowCard', {'mac': mac})['peers'] == []

    core, discovery = new_controller()
    assert discovery.zones[mac] == node and node in core.dynamic_zones
    assert core.zones[node].automation_paused
    assert discovery.rpc('getEspNowStatus', {})['peers'] == []
    assert discovery.rpc('scanEspNow', {})['ok']
    assert discovery.rpc('pairEspNow', {'mac': mac})['peers'][0]['node_id'] == node
    assert not core.zones[node].automation_paused
