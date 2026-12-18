import threading
import time
import sys
from types import SimpleNamespace

import pytest

from gateway.discovery import Discovery
from gateway.platform import EspNowGatewayDevice, Platforms, mqtt
from gateway.protocol import dumps, loads, now_ms, station_mac, valid_command
from gateway.storage import Store
from scripts.provision_platform import add_discovery_widget, dashboard, provision_discovery, remove_legacy_irrigation_panels
from serial_bridge.bridge import encode_command
from simulator.device import DiscoverySimulation

MAC = '02:00:00:00:00:01'


def harness(store, simulation=False, platforms=None):
    core = SimpleNamespace(
        lock=threading.RLock(), clock=time.monotonic, bridge_seen=time.monotonic(),
        session='session', cfg={'bridge_timeout_sec': 8, 'max_frame_age_sec': 5,
                                'simulation_only': simulation, 'platforms': platforms or {}}
    )
    discovery = Discovery(core, store)

    def receive(frame, session='session', stamp=None):
        discovery.receive({'session': session, 'ts': stamp if stamp is not None else now_ms(), 'frame': frame})

    radio = DiscoverySimulation(receive)

    def send(command):
        valid_command(command, core.session)
        if command['action'] == 'SET_POLL':
            assert encode_command(command, 7000).decode().split() == [
                'CTRL_ESPNOW', command['command_id'], '7000', command['mac'], 'SET_POLL',
                str(command['interval_min']),
            ]
        if command['action'] == 'UNPAIR_ESPNOW':
            assert encode_command(command, 7000).decode().split() == [
                'UNPAIR_ESPNOW', command['command_id'], '7000', command['mac'],
            ]
        radio.command(command)
        return True

    core.send = send
    return discovery, radio, receive


def test_scan_pair_first_sample_and_restart(tmp_path):
    path = tmp_path/'test.db'
    store = Store(path)
    discovery, radio, receive = harness(store, True)
    scope = discovery.destination
    pair = {'mac': MAC}
    assert discovery.rpc('pairEspNow', pair)['error'] == 'scan_required'
    assert discovery.rpc('scanEspNow', {})['candidates'][0]['mac'] == MAC

    frame = {'version': 1, 'type': 'espnow_sample', 'mac': MAC,
             'boot_id': 'boot', 'seq': 1, 'soil_moisture': 32}
    receive(frame)
    assert store.pending() == {}
    assert discovery.rpc('pairEspNow', pair)['peers'] == [{'mac': MAC, 'interval_min': 30}]
    assert store.pending() == {}
    receive(frame, 'another-session')
    receive(frame, stamp=now_ms()-6000)
    assert store.pending() == {}

    radio.tick()
    receive(frame)
    receive(frame)
    assert store.pending() == {scope: 1}
    assert 'soil_moisture' in discovery.rpc('getEspNowStatus', {})['peers'][0]
    sample = loads(store.peek(scope,'espnow_master')['body'])
    assert sample['mac'] == MAC
    assert sample['values']['mode'] == 'OFF'
    assert sample['values']['commissioned'] is False

    assert discovery.rpc('setEspNowPollInterval', {**pair, 'interval_min': 1440})['peers'][0]['interval_min'] == 1440
    assert radio.intervals[MAC] == 1440
    with pytest.raises(ValueError):
        discovery.rpc('setEspNowPollInterval', {**pair, 'interval_min': 1441})

    reopened = Store(path)
    restored, _, _ = harness(reopened, True)
    physical, _, _ = harness(reopened)
    assert restored.rpc('getEspNowStatus', {})['peers'] == [{'mac': MAC, 'interval_min': 1440}]
    assert physical.rpc('getEspNowStatus', {})['peers'] == []
    assert reopened.peek(physical.destination, 'espnow_master') is None
    reply = discovery.rpc('unpairEspNow', pair)
    assert reply['peers'] == [] and reply['candidates'] == []
    assert MAC not in radio.paired
    receive({**frame, 'seq': 2})
    assert store.pending() == {scope: 1}
    assert restored.rpc('getEspNowStatus', {})['peers'] == []
    assert discovery.rpc('pairEspNow', pair)['error'] == 'scan_required'
    assert discovery.rpc('scanEspNow', {})['ok']
    assert discovery.rpc('pairEspNow', pair)['peers'] == [{'mac': MAC, 'interval_min': 30}]


def test_plant_profile_rpc_routes_by_paired_mac_without_exposing_formula():
    store = Store(':memory:')
    discovery, _, _ = harness(store)
    params = {'mac': MAC, 'revision': 1, 'crop ID': 'Tomato',
              'soil_type': 'Loam Soil', 'Seedling Stage': 'Flowering'}
    assert discovery.rpc('getEspNowPlantProfile', params)['error'] == 'espnow_pair_required'
    store.pair_espnow(discovery.destination, MAC)
    discovery.zones[MAC] = 'node_02'
    calls = []
    profile = {key: params[key] for key in ('crop ID', 'soil_type', 'Seedling Stage')}

    def rpc(node, method, arguments, source, received=None):
        calls.append((node, method, arguments, source))
        return {'ok': True, 'revision': 2, 'profile': profile,
                'combinations': [('Tomato', 'Loam Soil', 'Flowering')],
                'options': {key: [value] for key, value in profile.items()}, 'irrigation_formula': {}}

    discovery.core.rpc = rpc
    response = discovery.rpc('setEspNowPlantProfile', params)
    assert calls == [('node_02', 'setPlantProfile', params, 'local'), ('node_02', 'getOptions', {}, 'local')]
    assert response['profile'] == profile
    assert response['revision'] == 2
    assert response['combinations'] == [('Tomato', 'Loam Soil', 'Flowering')]
    assert 'irrigation_formula' not in response


def test_espnow_sensor_samples_only_publish_at_configured_interval(monkeypatch):
    store = Store(':memory:')
    platforms = {'coreiot': {'enabled': True, 'espnow_gateway_enabled': True}}
    discovery, _, receive = harness(store, platforms=platforms)
    store.pair_espnow(discovery.destination, MAC)
    discovery.intervals[MAC] = 1
    stamp = now_ms()
    monkeypatch.setattr('gateway.discovery.now_ms', lambda: stamp)
    for seq, offset, soil in [(1, 0, 30), (2, 2000, 31), (3, 58000, 32), (4, 0, 33)]:
        stamp += offset
        receive({'version': 1, 'type': 'espnow_sample', 'mac': MAC, 'boot_id': 'boot',
                 'seq': seq, 'soil_moisture': soil}, stamp=stamp)
        expected = 1 if seq < 3 else 2
        assert store.pending() == {discovery.destination: expected, discovery.coreiot_destination: expected}
        assert discovery.latest[MAC]['soil_moisture'] == (30 if seq < 3 else 32)
    with store.tx() as db:
        latest = db.execute('SELECT body FROM espnow_latest WHERE mac=?', (MAC,)).fetchone()
        assert loads(latest[0])['soil_moisture'] == 33


@pytest.mark.parametrize('profile', ['', 'Irrigation'])
def test_registration_precedes_telemetry_and_retries_on_reconnect(monkeypatch, profile):
    sent = []
    acknowledged = False

    class Client:
        def publish(self, topic, payload, qos, retain):
            sent.append((topic, loads(payload)))
            assert qos == 1 and not retain
            return SimpleNamespace(rc=mqtt.MQTT_ERR_SUCCESS, wait_for_publish=lambda timeout: None,
                                   is_published=lambda: acknowledged)

    monkeypatch.setattr(sys.modules[EspNowGatewayDevice.__module__], 'create', lambda *args, **kwargs: Client())
    store = Store(':memory:')
    discovery, _, _ = harness(store)
    client = EspNowGatewayDevice({'tls': False, 'espnow_device_profile': profile}, store, discovery, 'token', None, None)
    row = {'kind': 'telemetry', 'body': dumps({'mac': MAC, 'ts': 123, 'values': {'soil_moisture': 32}})}
    assert client._publish_row(row) is None
    acknowledged = True
    client._publish_row(row)
    client._publish_row(row)
    client.generation += 1
    client._publish_row(row)
    registration = ('v1/gateway/connect', {'device': 'ESP32 '+MAC, **({'type': profile} if profile else {})})
    telemetry = ('v1/gateway/telemetry', {'ESP32 '+MAC: [{'ts': 123, 'values': {'soil_moisture': 32}}]})
    assert sent == [registration, registration, telemetry, telemetry, registration, telemetry]


def test_coreiot_espnow_uses_basic_gateway_and_independent_queue(monkeypatch):
    local_cfg = {'enabled': True, 'auth_type': 'access_token', 'token_prefix': 'LOCAL', 'tls': False}
    coreiot_cfg = {'enabled': True, 'espnow_gateway_enabled': True, 'espnow_device_profile': 'Field Sensors',
                   'auth_type': 'mqtt_basic', 'token_prefix': 'COREIOT', 'tls': False}
    cfg = {'platforms': {'local': local_cfg, 'coreiot': coreiot_cfg}}
    store = Store(':memory:')
    discovery, _, receive = harness(store, platforms=cfg['platforms'])
    discovery.core.zones = {}
    assert discovery.coreiot_destination == 'coreiot-espnow'
    store.pair_espnow(discovery.destination, MAC)

    sample = {'version': 1, 'type': 'espnow_sample', 'mac': MAC,
              'boot_id': 'boot', 'seq': 1, 'soil_moisture': 30}
    receive(sample)
    receive(sample)
    assert store.pending() == {'local-espnow': 1, 'coreiot-espnow': 1}
    store.ack(store.peek('local-espnow', 'espnow_master')['id'])
    pending = store.peek('coreiot-espnow', 'espnow_master')
    assert pending

    clients = []
    publications = []

    class Client:
        def publish(self, topic, payload, **kwargs):
            publications.append((topic, loads(payload)))
            return SimpleNamespace(rc=mqtt.MQTT_ERR_SUCCESS, wait_for_publish=lambda timeout: None,
                                   is_published=lambda: True)

    def create(client_id, username, password, ca, tls):
        clients.append((client_id, username, password))
        return Client()

    monkeypatch.setattr(sys.modules[EspNowGatewayDevice.__module__], 'create', create)
    monkeypatch.delenv('LOCAL_ESPNOW_GATEWAY_TOKEN', raising=False)
    monkeypatch.setenv('COREIOT_GATEWAY_USERNAME', 'gateway-user')
    monkeypatch.setenv('COREIOT_GATEWAY_PASSWORD', 'gateway-password')
    monkeypatch.setenv('COREIOT_GATEWAY_CLIENT_ID', 'gateway-client')
    platforms = Platforms(cfg, store, discovery.core, discovery)
    try:
        assert clients == [('gateway-client', 'gateway-user', 'gateway-password')]
        client, = platforms.clients
        assert client.rpc_topic == 'v1/gateway/rpc'
        client._publish_row(pending)
        assert publications[0] == ('v1/gateway/connect', {'device': 'ESP32 '+MAC, 'type': 'Field Sensors'})
        assert publications[1][0] == 'v1/gateway/telemetry'
        assert publications[1][1]['ESP32 '+MAC][0]['values'] == {
            'temperature': None, 'humidity': None, 'MOI': 30.0,
            'pump_time': 0, 'email': '',
        }
        client._publish_row({'kind': 'rpc_latency', 'body': dumps({
            'mac': MAC, 'ts': 123, 'values': {'rpc_latency_ms': 80},
        })})
        assert publications[-1][1]['ESP32 '+MAC][0]['values'] == {'rpc_latency_ms': 80}
        monkeypatch.setattr(EspNowGatewayDevice, 'start', lambda self: None)
        monkeypatch.setattr(EspNowGatewayDevice, 'stop', lambda self: None)
        local_client = EspNowGatewayDevice(local_cfg, store, discovery, 'local-token', None, None)
        new_credentials = {'client_id': 'new-client', 'username': 'new-user', 'password': 'new-password'}
        assert local_client._handle_rpc('setCoreIoTMqtt', new_credentials, None) == {'ok': True, 'mqtt_saved': True}
        assert platforms.coreiot_gateway is not client
        assert clients[-1] == ('new-client', 'new-user', 'new-password')
        assert store.peek('coreiot-espnow', 'espnow_master') == pending
        assert client._handle_rpc('setCoreIoTMqtt', new_credentials, None)['ok'] is False

        restarted = Platforms(cfg, store, discovery.core, discovery)
        try:
            assert clients[-1] == ('new-client', 'new-user', 'new-password')
        finally:
            restarted.executor.shutdown()
    finally:
        platforms.executor.shutdown()


def test_provision_discovery_adds_only_parent_and_preserves_dashboard(tmp_path):
    data = dashboard({'node_01': 'existing-device'}, True)
    original = set(data['configuration']['widgets'])
    requests = []

    class Api:
        url = 'http://localhost:8080'

        def request(self, method, path, **kwargs):
            requests.append((method, path))
            if path == '/api/tenant/devices':
                return None
            if path == '/api/device':
                assert kwargs['json']['additionalInfo']['gateway'] is True
                return {'id': {'id': 'gateway-device'}}
            if path.endswith('/credentials'):
                return {'credentialsType': 'ACCESS_TOKEN', 'credentialsId': 'sample-token'}
            if path == '/api/widgetType':
                assert 'scanEspNow' in kwargs['json']['descriptor']['controllerScript']
                return {'fqn': 'espnow_discovery_v1'}
            if path == '/api/dashboard/old-dashboard':
                return data
            assert path == '/api/dashboard'
            assert kwargs['json'] is data
            return {'id': {'id': 'old-dashboard'}}

    tokens = tmp_path/'tokens.env'
    provision_discovery(Api(), tokens, {'LOCAL_TOKEN_NODE_01': 'existing'}, 'old-dashboard', False)
    add_discovery_widget(data, 'gateway-device', 'tenant.espnow_discovery_v1')
    widgets = data['configuration']['widgets']
    assert original.issubset(widgets) and len(widgets) == 2
    assert requests.count(('POST','/api/device')) == 1
    assert 'LOCAL_ESPNOW_GATEWAY_TOKEN="sample-token"' in tokens.read_text()


def test_replace_static_panels_preserves_other_widgets_and_registration():
    data = dashboard({'node_01': 'first-device', 'node_02': 'second-device', 'node_03': 'third-device'}, True)
    config = data['configuration']
    widgets = config['widgets']
    layouts = config['states']['default']['layouts']
    original = set(widgets)
    layouts['mobile'] = {'widgets': dict(layouts['main']['widgets'])}
    remaining = next(wid for wid, widget in widgets.items() if widget['config']['title'] == 'node_03')
    add_discovery_widget(data, 'espnow-device', 'tenant.espnow_discovery_v1')
    discovery_id, = set(widgets) - original
    assert remove_legacy_irrigation_panels(data) == 2
    assert set(widgets) == {remaining, discovery_id}
    assert set(layouts['main']['widgets']) == {remaining, discovery_id}
    assert set(layouts['mobile']['widgets']) == {remaining}
    assert remove_legacy_irrigation_panels(data) == 0
    assert station_mac('a0:b1:c2:d3:e4:f5') == 'A0:B1:C2:D3:E4:F5'
