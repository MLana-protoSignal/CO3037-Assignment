"""MQTT transport; callbacks never wait on network operations."""
import os, ssl, threading, logging
import paho.mqtt.client as mqtt
from gateway.protocol import dumps, loads, new_id
log=logging.getLogger(__name__)

def create(client_id,username,password=None,ca=None,tls=False):
    c=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,client_id=client_id,protocol=mqtt.MQTTv311,clean_session=True)
    c.username_pw_set(username,password)
    # When tls=False, do NOT call any TLS setup method: MQTT over plain TCP.
    # When tls=True, verify the broker certificate with the system/custom CA.
    if tls:
        c.tls_set_context(ssl.create_default_context(cafile=ca))
    c.reconnect_delay_set(1,30); c.max_queued_messages_set(100); c.max_inflight_messages_set(10)
    return c

class Broker:
    def __init__(self,role,on_message,on_connection=lambda _:None):
        self.connected=threading.Event(); self.role=role
        self.client=create('irrigation-'+role,role,os.environ['MQTT_'+role.upper()+'_PASSWORD'],os.getenv('MQTT_CA','secrets/tls/ca.crt'),True)
        c=self.client
        def connect(c,u,flags,reason,props):
            if reason.is_failure: log.error('broker connection rejected: %s',reason); return
            topics=['iot/bridge/status','iot/bridge/frame'] if role=='gateway' else ['iot/bridge/command']
            for t in topics: c.subscribe(t,1)
            self.connected.set(); on_connection(True)
        def disconnect(c,u,flags,reason,props): self.connected.clear(); on_connection(False)
        def message(c,u,msg):
            try:
                if msg.retain and msg.topic!='iot/bridge/status': return
                on_message(msg.topic,loads(msg.payload))
            except (ValueError,KeyError,TypeError): log.warning('invalid broker message',exc_info=True)
        c.on_connect=connect; c.on_disconnect=disconnect; c.on_message=message
    def start(self):
        self.client.connect_async(os.getenv('MQTT_HOST','localhost'),int(os.getenv('MQTT_PORT','8883')),keepalive=10); self.client.loop_start()
    def publish(self,topic,body,retain=False):
        if not self.connected.is_set(): return False
        try: return self.client.publish(topic,dumps(body),qos=1,retain=retain).rc==mqtt.MQTT_ERR_SUCCESS
        except (ValueError,RuntimeError): return False
    def stop(self): self.client.disconnect(); self.client.loop_stop()
