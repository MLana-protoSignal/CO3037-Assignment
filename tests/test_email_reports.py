import sys
from types import SimpleNamespace

from gateway.platform import EspNowGatewayDevice
from gateway.protocol import loads
from gateway.reports import EmailReports, INTERVAL_MS
from gateway.storage import Store


def test_hourly_report_uses_persisted_latest_samples_and_can_be_cancelled(monkeypatch, tmp_path):
    now = 1000
    monkeypatch.setattr('gateway.reports.now_ms', lambda: now)
    path = tmp_path / 'reports.sqlite'
    store = Store(path)
    reports = EmailReports(store)
    scope, destination = 'local-espnow', 'coreiot-espnow'
    node = 'espnow_master'
    for mac in ('first', 'second', 'missing'):
        store.pair_espnow(scope, mac)
    store.pair_espnow('local-espnow-demo', 'demo')
    for mac, seq, stamp, soil in [('first', 1, now, 22), ('first', 2, now - 1, 11),
                                  ('second', 1, now, 33)]:
        assert store.enqueue_espnow(scope, mac, 'boot', seq, stamp, {'soil_moisture': soil})
    assert reports.rpc('setEmailReport', {'email': 'owner@example.test'})['ok']
    store.db.close()
    store = Store(path)
    reports = EmailReports(store)
    now += INTERVAL_MS - 1
    reports.tick(scope, destination)
    assert store.peek(destination, node) is None
    now += 1
    reports.tick(scope, destination)
    row = store.peek(destination, node)
    report = loads(row['body'])['values']
    assert report['node_count'] == 3
    assert report['email'] == 'owner@example.test'
    assert report['report_type'] == 'espnow_summary'
    assert 'Soil moisture 22%' in report['report_body']
    assert 'Soil moisture 33%' in report['report_body']
    assert 'missing | No sample received' in report['report_body']
    assert 'demo' not in report['report_body']
    reports.tick(scope, destination)
    assert store.pending()[destination] == 1

    sent = []
    mqtt = SimpleNamespace(publish=lambda topic, body, **kw: sent.append((topic, loads(body))))
    monkeypatch.setattr(sys.modules[EspNowGatewayDevice.__module__], 'create', lambda *args, **kwargs: mqtt)
    discovery = SimpleNamespace(destination=scope, core=SimpleNamespace(reports=reports))
    client = EspNowGatewayDevice({'tls': False}, store, discovery, 'user', None, None, dest=destination)
    client._publish_row(row)
    assert sent == [('v1/devices/me/telemetry', loads(row['body']))]

    now += INTERVAL_MS * 3
    reports.tick(scope, destination)
    assert store.pending()[destination] == 1
    latest_row = store.peek(destination, node)
    assert latest_row['id'] != row['id']
    assert reports.rpc('cancelEmailReport', {})['email'] == ''
    client._publish_row(latest_row)
    assert len(sent) == 1
    now += INTERVAL_MS
    reports.tick(scope, destination)
    assert store.peek(destination, node) is None
