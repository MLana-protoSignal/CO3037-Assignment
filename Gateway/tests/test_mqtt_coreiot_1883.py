"""Offline regression tests for CoreIoT plain MQTT 1883 and outbox QoS1.

No real CoreIoT connection occurs; fake MQTT packets emulate CONNACK/PUBACK.
"""
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from gateway import mqtt as transport
from gateway import platform as platform_mod
from gateway.storage import Store


class FakeClient:
    def __init__(self, *args, **kwargs):
        self.tls_calls=[]
        self.user=None
        self.password=None
        self.mqtt_responses=[]
        self.published=[]
        self.subscriptions=[]
        self.connected=None
        self.on_connect=None
        self.on_disconnect=None
        self.on_connect_fail=None
        self.on_message=None

    def username_pw_set(self, username, password):
        self.user=username; self.password=password

    def tls_set_context(self, ctx):
        self.tls_calls.append(('tls_set_context',ctx))

    def tls_insecure_set(self, value):
        self.tls_calls.append(('tls_insecure_set',value))

    def reconnect_delay_set(self, *args): pass
    def max_queued_messages_set(self, *args): pass
    def max_inflight_messages_set(self, *args): pass

    def subscribe(self, topic, qos):
        self.subscriptions.append((topic,qos))
        return (0,123)

    def connect_async(self, host, port, keepalive):
        self.connected=(host,port,keepalive)
        return 0

    def loop_start(self): pass
    def disconnect(self): pass
    def loop_stop(self): pass

    def publish(self, topic, payload, qos, retain):
        self.published.append((topic,payload,qos,retain))
        if self.mqtt_responses:
            return self.mqtt_responses.pop(0)
        return FakeInfo()


class FakeInfo:
    def __init__(self, rc=0, acknowledged=True, mid=42):
        self.rc=rc
        self.acknowledged=acknowledged
        self.mid=mid

    def wait_for_publish(self, timeout=5):
        return self.acknowledged

    def is_published(self):
        return self.acknowledged


class FakeReason:
    def __init__(self, value=0, description='Success'):
        self.value=value
        self.description=description
        self.is_failure=value!=0

    def __str__(self): return self.description


def create_device(monkeypatch, tmp_path=None):
    fake=FakeClient()
    monkeypatch.setattr(platform_mod,'create',lambda *args,**kwargs:fake)
    monkeypatch.setattr(platform_mod.mqtt,'MQTT_ERR_SUCCESS',0,raising=False)
    store=Store(':memory:')
    core=SimpleNamespace(lock=threading.RLock(), platform_connected={}, _attributes=lambda node:None)
    executor=ThreadPoolExecutor(max_workers=1)
    obj=platform_mod.DeviceClient('coreiot','node_01',
         {'host':'app.coreiot.io','port':1883,'tls':False,'auth_type':'mqtt_basic'},
         store,core,'mqtt_user',executor,threading.BoundedSemaphore(1),
         password='not-logged-password',client_id='test-device-01')
    return obj, fake, store, core, executor


def test_mqtt_factory_skips_tls_methods_for_port_1883(monkeypatch):
    clients=[]
    def factory(*args, **kwargs):
        c=FakeClient();clients.append(c);return c
    monkeypatch.setattr(transport.mqtt,'Client',factory)
    c=transport.create('test-device-01','mqtt_user','secret',tls=False)
    assert c is clients[0]
    assert c.tls_calls==[]
    assert (c.user,c.password)==('mqtt_user','secret')


def test_mqtt_factory_tls_enabled_when_requested(monkeypatch):
    clients=[]
    monkeypatch.setattr(transport.mqtt,'Client',lambda *args,**kwargs:clients.append(FakeClient()) or clients[-1])
    c=transport.create('test-device-02','mqtt_user','secret',tls=True)
    assert len(c.tls_calls)==1
    assert c.tls_calls[0][0]=='tls_set_context'


def test_connack_success_and_denial_and_safe_logging(monkeypatch,caplog):
    obj,client,store,core,executor=create_device(monkeypatch)
    try:
        with caplog.at_level(logging.INFO):
            obj._connect(client,None,None,FakeReason(4,'Bad username or password'),None)
            assert not obj.ready.is_set()
            assert core.platform_connected[('coreiot','node_01')] is False
            obj._connect(client,None,None,FakeReason(),None)
            assert obj.ready.is_set()
            assert core.platform_connected[('coreiot','node_01')] is True
            obj._disconnect(client,None,None,FakeReason(7,'Network disconnect'),None)
            assert not obj.ready.is_set()
        assert ('v1/devices/me/rpc/request/+',1) in client.subscriptions
        assert 'CONNACK rejected' in caplog.text
        assert 'CONNACK accepted' in caplog.text
        assert 'not-logged-password' not in caplog.text
    finally:
        executor.shutdown(wait=False)


def test_publish_ack_removes_outbox_and_keeps_qos_1(monkeypatch,caplog):
    obj,client,store,core,executor=create_device(monkeypatch)
    try:
        store.enqueue('coreiot','node_01','telemetry',{'temperature':30.0})
        assert store.pending()=={'coreiot':1}
        with caplog.at_level(logging.INFO):
            obj.start()
            assert client.connected==('app.coreiot.io',1883,30)
            obj.ready.set()
            for _ in range(100):
                if not store.pending():break
                time.sleep(.01)
            obj.stop()
        assert store.pending()=={}
        assert client.published
        assert client.published[0][0]=='v1/devices/me/telemetry'
        assert client.published[0][2]==1
        assert 'PUBACK received' in caplog.text
        assert 'not-logged-password' not in caplog.text
    finally:
        executor.shutdown(wait=False)


def test_failed_publish_is_retained_for_retry(monkeypatch,caplog):
    obj,client,store,core,executor=create_device(monkeypatch)
    try:
        store.enqueue('coreiot','node_01','telemetry',{'soil_moisture':42})
        client.mqtt_responses=[FakeInfo(rc=5,acknowledged=False)]
        with caplog.at_level(logging.WARNING):
            obj.start();obj.ready.set()
            for _ in range(50):
                if client.published:break
                time.sleep(.01)
            obj.stop()
        assert len(client.published)>=1
        assert store.pending()=={'coreiot':1}
        assert 'publish rejected locally' in caplog.text
    finally:
        executor.shutdown(wait=False)


def test_puback_timeout_retains_and_then_retries(monkeypatch,caplog):
    obj,client,store,core,executor=create_device(monkeypatch)
    try:
        store.enqueue('coreiot','node_01','telemetry',{'soil_moisture':42})
        client.mqtt_responses=[FakeInfo(acknowledged=False),FakeInfo(acknowledged=True)]
        with caplog.at_level(logging.INFO):
            obj.start();obj.ready.set()
            for _ in range(220):
                if not store.pending():break
                time.sleep(.01)
            obj.stop()
        assert len(client.published)>=2
        assert store.pending()=={}
        assert 'PUBACK timeout' in caplog.text
        assert 'PUBACK received' in caplog.text
    finally:
        executor.shutdown(wait=False)


def test_coreiot_credentials_missing_never_reuse_token(monkeypatch):
    from gateway.config import load
    cfg=load('config/demo.yaml')
    for dest in ('local','thingsboard_cloud'):
        cfg['platforms'][dest]['enabled']=False
    monkeypatch.setenv('COREIOT_USERNAME_NODE_01','mqtt-user')
    monkeypatch.delenv('COREIOT_PASSWORD_NODE_01',raising=False)
    monkeypatch.setenv('COREIOT_TOKEN_NODE_01','legacy-token')
    core=SimpleNamespace(zones={'node_01':{}})
    p=platform_mod.Platforms(cfg,None,core)
    assert p.clients==[]
    p.executor.shutdown(wait=False)


def test_sqlite_outbox_independent_by_platform():
    s=Store(':memory:')
    s.enqueue('coreiot','node_01','telemetry',{'temperature':30})
    s.enqueue('local','node_01','telemetry',{'temperature':31})
    s.ack(s.peek('coreiot','node_01')['id'])
    assert s.pending()=={'local':1}
