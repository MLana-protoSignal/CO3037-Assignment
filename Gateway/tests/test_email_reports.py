import sys
from types import SimpleNamespace

from gateway.platform import EspNowGatewayDevice
from gateway.protocol import dumps, loads
from gateway.reports import EmailReports
from gateway.storage import Store


def test_coreiot_subnode_telemetry_uses_current_recipient(monkeypatch, tmp_path):
    mac = '02:00:00:00:00:01'
    scope, destination = 'local-espnow', 'coreiot-espnow'
    with Store(tmp_path / 'gateway.db').tx() as db:
        db.execute("INSERT INTO meta VALUES('email_report',?)",
                   (dumps({'email': 'previous@example.test', 'next_at': 1000}),))
    store = Store(tmp_path / 'gateway.db')
    store.enqueue(destination, 'espnow_master', 'email_report', {'values': {'report_type': 'espnow_summary'}})
    store.pair_espnow(scope, mac)
    store.enqueue_espnow(scope, mac, 'boot', 1, 1234, {
        'temperature': 28, 'air_humidity': 63, 'soil_moisture': 30, 'pump_time': 8,
    }, extra_destination=destination)
    reports = EmailReports(store)

    sent = []
    ack = SimpleNamespace(rc=0, wait_for_publish=lambda **kw: None, is_published=lambda: True)

    def publish(topic, payload, **kwargs):
        sent.append((topic, loads(payload)))
        return ack

    mqtt = SimpleNamespace(publish=publish)
    monkeypatch.setattr(sys.modules[EspNowGatewayDevice.__module__], 'create', lambda *args, **kwargs: mqtt)
    discovery = SimpleNamespace(destination=scope, simulation=False, core=SimpleNamespace(reports=reports))
    client = EspNowGatewayDevice({'tls': False}, store, discovery, 'user', None, None, dest=destination)
    row = store.peek(destination, 'espnow_master')
    assert row['kind'] == 'telemetry'

    for method, params, expected in (
        ('getEmailReport', {}, 'previous@example.test'),
        ('setEmailReport', {'email': 'owner@example.test'}, 'owner@example.test'),
        ('cancelEmailReport', {}, ''),
    ):
        assert reports.rpc(method, params) == {'ok': True, 'email': expected}
        client._publish_row(row)
        assert sent[-1] == ('v1/gateway/telemetry', {f'ESP32 {mac}': [{'ts': 1234, 'values': {
            'temperature': 28, 'humidity': 63, 'MOI': 30, 'pump_time': 8, 'email': expected,
        }}]})
    assert store.pending() == {scope: 1, destination: 1}
