import sys
import threading
from types import SimpleNamespace

import pytest

from ai.engine import Engine
from gateway.discovery import Discovery
from gateway.platform import EspNowGatewayDevice
from gateway.protocol import dumps, loads, pump_seconds, valid_command, MAX_ESPNOW_PUMP_SECONDS
from tests.test_gateway import Harness


def test_coreiot_child_rpc_runs_one_pulse_in_manual_mode(monkeypatch):
    h = Harness()
    mac = '02:00:00:00:00:01'
    discovery = Discovery(h.g, h.store)
    discovery.zones[mac] = h.n
    h.store.pair_espnow(discovery.destination, mac)
    published = []
    subscriptions = []

    class MqttClient:
        def publish(self, topic, payload, **kwargs):
            published.append((topic, loads(payload)))

        def subscribe(self, topic, qos):
            subscriptions.append((topic, qos))
            return 0, 1

    monkeypatch.setattr(sys.modules[EspNowGatewayDevice.__module__], 'create', lambda *args, **kwargs: MqttClient())
    executor = SimpleNamespace(submit=lambda task, *args: task(*args))
    cfg = {'tls': False, 'host': 'broker', 'port': 1883}
    client = EspNowGatewayDevice(cfg, h.store, discovery, 'user', executor, threading.BoundedSemaphore(1),
                                 dest='coreiot-espnow-demo')
    def connect():
        client._connect(client.c, None, None, SimpleNamespace(is_failure=False, value=0), None)

    connect()
    assert subscriptions == [('v1/gateway/rpc', 1)]
    name = 'ESP32 Demo '+mac

    def send(req, params, *, method='setPumpTime', child=name):
        body = {'device':child,'data':{'id':req,'method':method,'params':params}}
        client._message(client.c, None, SimpleNamespace(topic='v1/gateway/rpc', payload=dumps(body), retain=False))
        topic, response = published[-1]
        assert topic == 'v1/gateway/rpc'
        assert response['device'] == child and response['id'] == req
        return response['data']

    assert send(1, 5)['error'] == 'wrong_mode'
    h.arm('MANUAL')
    assert send(2, {'pump_time': 100})['error'] == 'pump_time_exceeds_limit'
    assert send(3, 5, child='ESP32 Demo 02:00:00:00:00:02')['error'] == 'unknown_device'
    assert send(4, {'mode': 'OFF'}, method='setMode')['error'] == 'unsupported_method'
    published_count = len(published)
    message = SimpleNamespace(topic='v1/gateway/rpc', retain=True, payload=dumps({
        'device':name, 'data':{'id':5,'method':'setPumpTime','params':5}
    }))
    client._message(client.c, None, message)
    assert len(published) == published_count
    assert not h.commands
    assert send(5, 5) == {'ok':True,'success':True,'pump_time':5,
                          'status':'accepted','command_id':h.commands[-1]['command_id']}
    assert h.commands[-1]['duration_sec'] == 5
    assert send(5, 5)['success']
    assert len(h.commands) == 1
    connect()
    assert send(5, 5)['error'] == 'rpc replay'
    assert len(h.commands) == 1
    h.flush()
    assert h.z.pump
    assert send(6, {'pump_time': 0})['status'] == 'stop_requested'
    assert h.commands[-1]['action'] == 'PUMP_OFF'
    h.flush()
    assert h.z.mode == 'OFF' and h.z.pump is False


@pytest.mark.parametrize('params', [True, -1, 4.5, '5', {'seconds': 5, 'pump_time': None}])
def test_pump_time_rejects_invalid_seconds(params):
    with pytest.raises(ValueError, match='pump_time'):
        pump_seconds(params)


@pytest.mark.parametrize('params', [5, 5.0, {'seconds':5}, {'pump_time':5}])
def test_pump_time_accepts_numeric_rpc_formats(params):
    assert pump_seconds(params) == 5


def test_ten_minute_rpc_uses_one_espnow_pulse():
    h = Harness()
    h.arm('MANUAL')
    h.z.spec.update(espnow_mac='02:00:00:00:00:01',
                    max_timed_pump_duration_sec=600, max_timed_pump_sec_per_hour=600)
    assert pump_seconds(10**12) == 10**12
    assert h.rpc('setPumpTime', {'pump_time': 601})['ok']
    command, = h.commands
    assert command['action'] == 'PUMP_ON'
    assert valid_command(command, h.session)['duration_sec'] == 601
    assert h.z.deadline == h.clock() + 601 + h.cfg['ack_timeout_sec']


def test_ai_error_is_reported_for_the_matching_espnow_mac():
    h = Harness()
    mac = '02:00:00:00:00:01'
    other_mac = '02:00:00:00:00:02'
    h.z.spec['espnow_mac'] = mac
    discovery = Discovery(h.g, h.store)
    for peer in (mac, other_mac):
        h.store.pair_espnow(discovery.destination, peer)
    model = Engine({})
    h.g.ai = model
    model.model = object()
    model.profiles = {('Tomato', 'Loam Soil', 'Flowering')}
    model.ranges = {'MOI': (30, 80), 'temp': (20, 40), 'humidity': (20, 90)}
    h.z.profile = dict(zip(('crop ID', 'soil_type', 'Seedling Stage'), next(iter(model.profiles))))
    h.z.data.update(soil_moisture=25, temperature=15, air_humidity=65)
    h.g._auto(h.n)
    peers = discovery.rpc('getEspNowStatus', {})['peers']
    assert peers[0]['mac'] == mac
    assert peers[0]['anomaly'] == 'sensor outside training range: MOI=25 [30, 80], temp=15 [20, 40]'
    assert peers[1]['mac'] == other_mac and not peers[1].get('anomaly')
    assert discovery.rpc('getEspNowPlantProfile', {'mac': mac})['combinations'] == model.supported_profiles()


def test_coreiot_espnow_accepts_long_duration_without_switching_mode():
    h = Harness()
    h.z.spec.update(espnow_mac='02:00:00:00:00:01',
                    max_timed_pump_duration_sec=600, max_timed_pump_sec_per_hour=600)
    assert h.z.mode == 'OFF'
    assert h.rpc('setMode', {'mode': 'MANUAL'})['error'] == 'always_auto'
    assert h.rpc('setPumpTime', MAX_ESPNOW_PUMP_SECONDS + 1, source='coreiot')['error'] == 'duration_not_supported'
    assert h.rpc('setPumpTime', 100001, source='coreiot') == {
        'ok': False, 'error': 'pump_time_exceeds_limit', 'max_pump_duration_sec': 100000,
    }
    assert h.rpc('setPumpTime', 100000, source='coreiot')['ok']
    command, = h.commands
    assert valid_command(command, h.session)['duration_sec'] == 100000
