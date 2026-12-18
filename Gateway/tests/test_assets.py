import json
from pathlib import Path
import yaml
from cryptography import x509
from scripts import setup
from scripts.provision_platform import dashboard,widget_type

def test_tls_generation(tmp_path,monkeypatch):
    monkeypatch.setattr(setup,'ROOT',tmp_path); setup.generate(); setup.generate(); cert=x509.load_pem_x509_certificate((tmp_path/'secrets/tls/server.crt').read_bytes()); root=x509.load_pem_x509_certificate((tmp_path/'secrets/tls/ca.crt').read_bytes()); assert cert.issuer==root.subject
    cert.verify_directly_issued_by(root)
    assert 'localhost' in cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value.get_values_for_type(x509.DNSName)
    assert '.env' in [p.name for p in tmp_path.iterdir()]

def test_dashboard_template():
    d=dashboard({'node_01':'a','node_02':'b'},False); conf=d['configuration']; assert len(conf['widgets'])==2; assert all(w['type']=='rpc' for w in conf['widgets'].values())
    for w in conf['widgets'].values():
        if w['type']=='rpc': assert w['config']['targetDevice']['entityAliasId'] in conf['entityAliases'] and not w['config']['settings']['localAdmin']
    assert 'readSensors' in widget_type()['descriptor']['templateHtml']

def test_compose_security_defaults():
    s=yaml.safe_load(Path('docker-compose.yml').read_text())['services']; assert s['mosquitto']['ports']==['127.0.0.1:8883:8883']; assert s['thingsboard-ce']['ports']==['127.0.0.1:8080:8080']; assert 'ports' not in s['postgres']; assert 'ports' not in s['gateway']

def test_formula_widget_assets_match():
    d=widget_type(); assert json.loads(Path('thingsboard/widget-type.json').read_text(encoding='utf-8'))==d
    assert 'setIrrigationFormula' in d['descriptor']['controllerScript']
    assert 'formulaSecret' not in d['descriptor']['templateHtml']
    assert all(k in d['descriptor']['templateHtml'] for k in ('area_dm2','depth_dm','flow_rate_lps','coefficient'))
    assert 'irrigation_control_v11' in d['fqn']

def test_upgrade_does_not_generate_dashboard_secrets(tmp_path,monkeypatch):
    monkeypatch.setattr(setup,'ROOT',tmp_path)
    (tmp_path/'.env').write_text('MQTT_GATEWAY_PASSWORD=old\nLOCAL_ADMIN_RPC_SECRET=local-only\n')
    setup.generate(); first=(tmp_path/'.env').read_text(); setup.generate()
    assert first==(tmp_path/'.env').read_text() and 'MQTT_GATEWAY_PASSWORD=old' in first and 'LOCAL_ADMIN_RPC_SECRET=local-only' in first
    assert 'IRRIGATION_ADMIN_RPC_SECRET=' not in first
