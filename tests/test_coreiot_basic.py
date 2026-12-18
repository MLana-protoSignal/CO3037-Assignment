"""CoreIoT MQTT Basic regression tests (MQTT transport is mocked, no network)."""
import importlib
import sys
import types
from pathlib import Path

import pytest
import yaml
from gateway.config import load, basic_key
from scripts import setup


def test_basic_key_mapping():
    assert basic_key('COREIOT', 'USERNAME', 'node-01') == 'COREIOT_USERNAME_NODE_01'
    assert basic_key('COREIOT', 'PASSWORD', 'node_02') == 'COREIOT_PASSWORD_NODE_02'


def test_coreiot_plaintext_allowed_but_other_cloud_requires_tls(tmp_path):
    c=yaml.safe_load(Path('config/gateway.yaml').read_text())
    assert c['platforms']['coreiot']['auth_type']=='mqtt_basic'
    c['platforms']['coreiot'].update(enabled=True,host='app.coreiot.io',port=1883,tls=False)
    p=tmp_path/'config.yaml'
    p.write_text(yaml.safe_dump(c))
    got=load(p)
    assert got['platforms']['coreiot']['tls'] is False
    assert got['platforms']['coreiot']['port']==1883
    assert got['platforms']['local']['tls'] is False
    c['platforms']['coreiot']['tls']=True
    p.write_text(yaml.safe_dump(c))
    assert load(p)['platforms']['coreiot']['tls'] is True
    # Must NOT weaken the original TLS policy for other remote platforms.
    c['platforms']['thingsboard_cloud'].update(enabled=True,tls=False)
    p.write_text(yaml.safe_dump(c))
    with pytest.raises(ValueError,match='cloud TLS'):
        load(p)
    c['platforms']['thingsboard_cloud']['tls']=True
    c['platforms']['coreiot']['auth_type']='access_token'
    p.write_text(yaml.safe_dump(c))
    with pytest.raises(ValueError,match='mqtt_basic'):
        load(p)


def test_demo_one_node_and_coreiot_plain_tcp():
    c=load('config/demo.yaml')
    assert [z['node_id'] for z in c['zones']]==['node_01']
    assert c['simulation_only'] is True
    assert c['platforms']['coreiot']['enabled'] is True
    assert c['platforms']['coreiot']['host']=='app.coreiot.io'
    assert c['platforms']['coreiot']['port']==1883
    assert c['platforms']['coreiot']['tls'] is False
    assert c['platforms']['local']['tls'] is False
    assert c['platforms']['thingsboard_cloud']['tls'] is True

def test_setup_creates_platform_credentials_without_legacy_coreiot_file(tmp_path,monkeypatch):
    monkeypatch.setattr(setup,'ROOT',tmp_path)
    setup.generate()
    assert not (tmp_path/'secrets/coreiot-basic.env').exists()
    file=tmp_path/'secrets/platform-tokens.env'
    file.write_text('COREIOT_USERNAME_NODE_01=unchanged\n')
    setup.generate()
    assert file.read_text()=='COREIOT_USERNAME_NODE_01=unchanged\n'


def test_credentials_routing(monkeypatch):
    """Use fake MQTT client to verify exact parameters without a network."""
    recorded=[]
    def fake_create(client_id,username,password=None,ca=None,tls=False):
        recorded.append((client_id,username,password,tls))
        return types.SimpleNamespace(on_connect=None,on_disconnect=None,on_message=None)
    fake=types.ModuleType('gateway.mqtt')
    fake.create=fake_create
    fake.mqtt=types.SimpleNamespace(MQTT_ERR_SUCCESS=0)
    import gateway
    # Save/import cleanly so other tests cannot inherit mocked modules.
    saved=sys.modules.get('gateway.platform')
    with monkeypatch.context() as patch:
        patch.setitem(sys.modules,'gateway.mqtt',fake)
        sys.modules.pop('gateway.platform',None)
        platform=importlib.import_module('gateway.platform')
        c=yaml.safe_load(Path('config/gateway.yaml').read_text())
        c['platforms']['coreiot']['enabled']=True
        c['platforms']['thingsboard_cloud']['enabled']=True
        for k in list(c['platforms']):
            c['platforms'][k]['tls']=True
        for n in ('node_01','node_02'):
            patch.setenv(f'COREIOT_USERNAME_{n.upper()}',f'core-{n}')
            patch.setenv(f'COREIOT_PASSWORD_{n.upper()}',f'pass-{n}')
            patch.setenv(f'COREIOT_CLIENT_ID_{n.upper()}',f'core-client-{n}')
            patch.setenv(f'TB_CLOUD_TOKEN_{n.upper()}',f'tb-token-{n}')
            patch.setenv(f'LOCAL_TOKEN_{n.upper()}',f'local-token-{n}')
        core=types.SimpleNamespace(zones={'node_01':{},'node_02':{}})
        x=platform.Platforms(c,None,core)
        assert len(x.clients)==6
        assert ('core-client-node_01','core-node_01','pass-node_01',True) in recorded
        assert any(item[1]=='tb-token-node_01' and item[2] is None for item in recorded)
        assert any(item[1]=='local-token-node_02' and item[2] is None for item in recorded)
        x.executor.shutdown(wait=False)
        # Missing Basic password must skip that CoreIoT client, not substitute a token.
        patch.delenv('COREIOT_PASSWORD_NODE_01')
        patch.setenv('COREIOT_TOKEN_NODE_01','old-token-should-not-be-used')
        recorded.clear()
        y=platform.Platforms(c,None,core)
        assert len(y.clients)==5
        assert not any(item[1]=='old-token-should-not-be-used' for item in recorded)
        y.executor.shutdown(wait=False)
    sys.modules.pop('gateway.platform',None)
    if saved is not None: sys.modules['gateway.platform']=saved


def test_compose_uses_platform_secrets_file():
    s=yaml.safe_load(Path('docker-compose.yml').read_text())
    env_files=s['services']['gateway']['env_file']
    assert 'secrets/platform-tokens.env' in env_files
    assert 'secrets/coreiot-basic.env' not in env_files
