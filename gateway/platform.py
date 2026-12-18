"""ThingsBoard Device MQTT API adapter, also used by compatible CoreIoT installations.
One device credential set per zone/destination; CoreIoT uses MQTT Basic.
"""
import logging, os, threading, time
from concurrent.futures import ThreadPoolExecutor
from gateway.mqtt import create, mqtt
from gateway.config import token_key, basic_key
from gateway.discovery import PRIORITY_RPC
from gateway.protocol import loads, dumps, new_id, rpc_nonce, is_safety_rpc, pump_seconds, station_mac
from gateway.reports import METHODS as EMAIL_REPORT_METHODS, REPORT_KIND
log=logging.getLogger(__name__)
DEVICE_RPC_TOPIC = 'v1/devices/me/rpc/request/+'
GATEWAY_RPC_TOPIC = 'v1/gateway/rpc'

class DeviceClient:
    def __init__(self,dest,node,cfg,store,core,username,executor,slots,password=None,client_id=None,*,rpc_topic=DEVICE_RPC_TOPIC):
        self.dest,self.node,self.cfg,self.store,self.core=dest,node,cfg,store,core
        self.executor,self.slots=executor,slots; self.ready=threading.Event(); self.done=threading.Event(); self.generation=0
        self.cache={}; self.cache_lock=threading.Lock(); self.published_count=0
        mqtt_client_id=client_id or ('ig-'+dest+'-'+node+'-'+new_id()[:6])
        self.client_id=mqtt_client_id
        # gateway.mqtt.create() calls tls_set_context() ONLY for tls=True.
        self.c=create(mqtt_client_id,username,password=password,ca=cfg.get('ca_file'),tls=cfg['tls'])
        self.c.on_connect=self._connect; self.c.on_disconnect=self._disconnect; self.c.on_message=self._message
        self.c.on_connect_fail=self._connect_fail
        self.username=username  # Used for diagnostics; never log the password.
        self.rpc_topic=rpc_topic

    def _set_disconnected(self):
        self.ready.clear()
        self._connection_changed(False)

    def _connection_changed(self, online):
        with self.core.lock:
            self.core.platform_connected[(self.dest,self.node)]=online
            if online:
                self.core._attributes(self.node)

    def _connect_fail(self,c,u):
        self._set_disconnected()
        log.warning('MQTT TCP/TLS connection failed %s/%s host=%s port=%s tls=%s; will retry',
                    self.dest,self.node,self.cfg['host'],self.cfg['port'],self.cfg['tls'])

    def _connect(self,c,u,flags,reason,props):
        code=getattr(reason,'value',reason)
        if reason.is_failure:
            self._set_disconnected()
            log.error('MQTT CONNACK rejected %s/%s code=%s reason=%s host=%s port=%s tls=%s',
                      self.dest,self.node,code,reason,self.cfg['host'],self.cfg['port'],self.cfg['tls'])
            return
        self.generation+=1
        sub_result=c.subscribe(self.rpc_topic,qos=1)
        if sub_result[0]!=mqtt.MQTT_ERR_SUCCESS:
            log.warning('MQTT RPC subscribe failed %s/%s rc=%s',self.dest,self.node,sub_result[0])
        self.ready.set()
        log.info('MQTT CONNACK accepted %s/%s code=%s client_id=%s host=%s port=%s tls=%s outbox=%s',
                 self.dest,self.node,code,self.client_id,self.cfg['host'],self.cfg['port'],self.cfg['tls'],self.store.pending())
        # Re-publish authoritative config after any reconnect, asynchronously via outbox.
        self._connection_changed(True)

    def _disconnect(self,c,u,flags,reason,props):
        self.generation+=1
        self._set_disconnected()
        log.warning('MQTT disconnected %s/%s code=%s reason=%s; outbox retained for retry',
                    self.dest,self.node,getattr(reason,'value',reason),reason)

    def _reply(self,req,body,child=None):
        if not self.ready.is_set(): return
        if child is not None:
            self.c.publish(GATEWAY_RPC_TOPIC,dumps({'device':child,'id':int(req),'data':body}),qos=1,retain=False)
        else:
            self.c.publish('v1/devices/me/rpc/response/'+req,dumps(body),qos=1,retain=False)

    def _is_safety(self, method, params):
        return is_safety_rpc(method,params)

    def _message(self,c,u,msg):
        if msg.retain: return
        child=None
        if self.rpc_topic==GATEWAY_RPC_TOPIC:
            try:
                if msg.topic!=GATEWAY_RPC_TOPIC: return
                data=loads(msg.payload)
                child=data['device']
                if not isinstance(child,str) or not 1<=len(child)<=255: return
                data=data['data']
                if not isinstance(data,dict) or type(data.get('id')) not in (str,int): return
                req=str(data['id'])
            except (ValueError,KeyError,TypeError): return
        else:
            req=msg.topic.rsplit('/',1)[-1]
        if not req.isascii() or not req.isdecimal() or len(req)>20: return
        if child is not None:
            req=str(int(req))
        try:
            if child is None:
                data=loads(msg.payload)
        except (ValueError,TypeError):
            self._reply(req,{'ok':False,'error':'invalid_rpc'})
            return
        try:
            method=data['method']
            params=data.get('params')
            if method=='setPumpTime':
                seconds=pump_seconds(params)
                params={**(params if isinstance(params,dict) else {}),'pump_time':seconds}
            else:
                params=params or {}
            if not isinstance(method,str) or not isinstance(params,dict): raise ValueError('invalid RPC')
        except (ValueError,KeyError,TypeError) as e:
            if data.get('method')=='setPumpTime':
                self._reply(req,{'ok':False,'success':False,'error':str(e)},child)
            else:
                self._reply(req,{'ok':False,'error':'invalid_rpc'},child)
            return
        if child is not None and method!='setPumpTime':
            self._reply(req,{'ok':False,'error':'unsupported_method'},child)
            return
        key=(self.generation,child,req); now=time.monotonic()
        safety=self._is_safety(method,params)
        with self.cache_lock:
            self.cache={k:v for k,v in self.cache.items() if now-v[0]<120}
            if key in self.cache:
                cached=self.cache[key][1]
                if cached is not None: self._reply(req,cached,child)
                return
            if not safety and not self.slots.acquire(blocking=False): self._reply(req,{'ok':False,'error':'busy'},child); return
            self.cache[key]=(now,None)
        if safety:
            # Safety RPC cannot wait behind ten-second sensor requests.
            self._rpc(key,req,method,params,now,release=False); return
        self.executor.submit(self._rpc,key,req,method,params,now)

    def _rpc(self,key,req,method,params,received,release=True):
        child=key[1]
        try:
            safety=self._is_safety(method,params)
            if time.monotonic()-received>2 and not safety: result={'ok':False,'error':'rpc_expired'}
            elif key[0]!=self.generation and not safety: result={'ok':False,'error':'rpc_disconnected'}
            else:
                if not safety and method not in ('getStatus','getOptions','getHistory','getEspNowStatus','getEmailReport'):
                    scope=self.dest+':'+(child or self.node)
                    if method=='setPumpTime' and 'nonce' not in params and 'issued_at_ms' not in params:
                        # CoreIoT rule chains can send a scalar instead of an object with freshness fields.
                        nonce=req
                        scope+=':setPumpTime'
                    else:
                        nonce=rpc_nonce(params)
                    if not self.store.accept_rpc(scope,nonce): raise ValueError('rpc replay')
                if child is None and method in EMAIL_REPORT_METHODS:
                    reports=getattr(self.core,'reports',None)
                    result=reports.rpc(method,params) if reports else {'ok':False,'error':'reports_unavailable'}
                else:
                    result=self._handle_rpc(method,params,received,child)
        except (KeyError,ValueError,TypeError) as e: result={'ok':False,'error':str(e)[:200]}
        except Exception: log.exception('RPC failed'); result={'ok':False,'error':'internal_error'}
        finally:
            if release: self.slots.release()
        if method=='setPumpTime': result={**result,'success':result['ok']}
        with self.cache_lock: self.cache[key]=(time.monotonic(),result)
        if key[0]==self.generation: self._reply(req,result,child)

    def _handle_rpc(self, method, params, received, child=None):
        return self.core.rpc(self.node,method,params,self.dest,received=received)

    def start(self):
        log.info('MQTT connecting %s/%s host=%s port=%s tls=%s auth=%s username=%s client_id=%s',
                 self.dest,self.node,self.cfg['host'],self.cfg['port'],self.cfg['tls'],
                 self.cfg.get('auth_type','access_token'),
                 self.username if self.cfg.get('auth_type')=='mqtt_basic' else '<access-token>',
                 self.client_id)
        self.c.connect_async(self.cfg['host'],self.cfg['port'],keepalive=30)
        self.c.loop_start()
        self.thread=threading.Thread(target=self._flush,daemon=True,name=f'outbox-{self.dest}-{self.node}')
        self.thread.start()

    def _publish_row(self, row):
        return self.c.publish('v1/devices/me/'+row['kind'],row['body'],qos=1,retain=False)

    def _flush(self):
        while not self.done.is_set():
            if not self.ready.wait(.5): continue
            try:
                row=self.store.peek(self.dest,self.node)
                if not row:
                    self.done.wait(.25)
                    continue
                info=self._publish_row(row)
                if info is None:
                    self.done.wait(1)
                    continue
                if info.rc!=mqtt.MQTT_ERR_SUCCESS:
                    log.warning('MQTT publish rejected locally %s/%s kind=%s id=%s rc=%s; outbox retained',
                                self.dest,self.node,row['kind'],row['id'],info.rc)
                    self.done.wait(1)
                    continue
                info.wait_for_publish(timeout=5)
                if info.is_published():
                    # QoS 1 PUBACK observed; only now remove the persisted outbox row.
                    self.store.ack(row['id'])
                    self.published_count+=1
                    log.info('MQTT PUBACK received %s/%s kind=%s id=%s mid=%s qos=1; outbox row removed',
                             self.dest,self.node,row['kind'],row['id'],getattr(info,'mid','?'))
                    if self.published_count%50==0:
                        log.info('MQTT outbox progress %s/%s published=%s pending=%s',
                                 self.dest,self.node,self.published_count,self.store.pending())
                else:
                    log.warning('MQTT PUBACK timeout %s/%s kind=%s id=%s; outbox retained',
                                self.dest,self.node,row['kind'],row['id'])
                    self.done.wait(1)
            except Exception:
                log.warning('outbox retry %s/%s; outbox retained',self.dest,self.node,exc_info=True)
                self.done.wait(2)

    def stop(self):
        self.done.set()
        self.c.disconnect()
        self.c.loop_stop()
        self.thread.join(timeout=6)


class EspNowGatewayDevice(DeviceClient):
    def __init__(self, cfg, store, discovery, username, executor, slots, *, dest=None, password=None, client_id=None):
        super().__init__(dest or discovery.destination,'espnow_master',cfg,store,discovery.core,
                         username,executor,slots,password,client_id,
                         rpc_topic=GATEWAY_RPC_TOPIC if dest else DEVICE_RPC_TOPIC)
        self.discovery = discovery
        self.registered = set()
        self.registration_generation = None

    def _connection_changed(self, online):
        if not online:
            return
        log.info('ESP-NOW gateway connected for %s', self.dest)

    def _device_name(self, mac):
        return ('ESP32 Demo ' if self.discovery.simulation else 'ESP32 ') + mac

    def _handle_rpc(self, method, params, received, child=None):
        if method == 'setCoreIoTMqtt':
            if child is not None or self.rpc_topic != DEVICE_RPC_TOPIC:
                return {'ok': False, 'error': 'local_gateway_required'}
            update = getattr(self.discovery, 'update_coreiot_mqtt', None)
            return update(params) if update else {'ok': False, 'error': 'coreiot_gateway_disabled'}
        if child is None: return self.discovery.rpc(method, params, received=received)
        try:
            mac=station_mac(child.rsplit(' ',1)[-1])
        except ValueError:
            return {'ok':False,'error':'unknown_device'}
        node=self.discovery.zones.get(mac)
        if child!=self._device_name(mac) or not node or mac not in self.store.espnow_peers(self.discovery.destination):
            return {'ok':False,'error':'unknown_device'}
        return self.core.rpc(node,method,params,'coreiot',received=received)

    def _is_safety(self, method, params):
        if self.rpc_topic==GATEWAY_RPC_TOPIC:
            return method=='setPumpTime' and is_safety_rpc(method,params)
        return method in PRIORITY_RPC

    def _publish_row(self, row):
        if row['kind']==REPORT_KIND:
            reports=self.core.reports
            with self.store.lock:
                if not reports.is_pending(row['id']):
                    return None
                return self.c.publish('v1/devices/me/telemetry',row['body'],qos=1,retain=False)
        sample = loads(row['body'])
        name = self._device_name(sample['mac'])
        generation = self.generation
        if self.registration_generation != generation:
            self.registered.clear()
            self.registration_generation = generation
        if name not in self.registered:
            payload = {'device': name}
            profile = self.cfg.get('espnow_device_profile')
            if profile:
                payload['type'] = profile
            registration = self.c.publish('v1/gateway/connect',dumps(payload),qos=1,retain=False)
            if registration.rc != mqtt.MQTT_ERR_SUCCESS:
                log.warning('ESP-NOW device registration send failed for %s; retrying', name)
                return None
            registration.wait_for_publish(timeout=5)
            if not registration.is_published() or generation != self.generation:
                log.warning('ESP-NOW device registration unconfirmed for %s; retrying', name)
                return None
            self.registered.add(name)
        values=sample['values']
        if self.rpc_topic==GATEWAY_RPC_TOPIC and row['kind']!='rpc_latency':
            values={
                'temperature': values.get('temperature'),
                'humidity': values.get('air_humidity'),
                'MOI': values['soil_moisture'],
                'pump_time': values.get('pump_time', 0),
                'email': '',
            }
        payload = {name: [{'ts': sample['ts'], 'values': values}]}
        if generation != self.generation:
            return None
        return self.c.publish('v1/gateway/telemetry',dumps(payload),qos=1,retain=False)


class Platforms:
    def __init__(self,cfg,store,core,discovery=None):
        self.executor=ThreadPoolExecutor(max_workers=8,thread_name_prefix='rpc'); self.slots=threading.BoundedSemaphore(8); self.clients=[]
        self.credential_lock = threading.Lock()
        self.coreiot_gateway = None
        self.coreiot_cfg = cfg['platforms'].get('coreiot')
        self.discovery = discovery
        self.store = store
        self.stopping = False
        for dest,p in cfg['platforms'].items():
            if not p['enabled']: continue
            for n in core.zones:
                if n in getattr(core,'dynamic_zones',()): continue
                if p.get('auth_type','access_token')=='mqtt_basic':
                    # Per-device MQTT Basic credentials, NOT CoreIoT web-login credentials.
                    prefix=p['token_prefix']
                    username=os.getenv(basic_key(prefix,'USERNAME',n),'').strip()
                    password=os.getenv(basic_key(prefix,'PASSWORD',n),'')
                    client_id=os.getenv(basic_key(prefix,'CLIENT_ID',n),'').strip() or None
                    if not username or not password:
                        log.warning('missing MQTT Basic credentials for %s/%s; outbox retained',dest,n)
                        continue
                    self.clients.append(DeviceClient(dest,n,p,store,core,username,self.executor,self.slots,password=password,client_id=client_id))
                else:
                    token=os.getenv(token_key(p['token_prefix'],n),'').strip()
                    if not token: log.warning('missing token for %s/%s; destination outbox retained',dest,n); continue
                    self.clients.append(DeviceClient(dest,n,p,store,core,token,self.executor,self.slots))
        local = cfg['platforms'].get('local', {})
        token = os.getenv('LOCAL_ESPNOW_GATEWAY_TOKEN', '').strip()
        if discovery is not None and local.get('enabled') and token:
            self.clients.append(EspNowGatewayDevice(local,store,discovery,token,self.executor,self.slots))
        if discovery is not None and discovery.coreiot_destination:
            discovery.update_coreiot_mqtt = self.update_coreiot_mqtt
            with store.tx() as db:
                saved = db.execute("SELECT value FROM meta WHERE key='coreiot_gateway_mqtt'").fetchone()
            credentials = loads(saved[0]) if saved else {
                'username': os.getenv('COREIOT_GATEWAY_USERNAME', '').strip(),
                'password': os.getenv('COREIOT_GATEWAY_PASSWORD', ''),
                'client_id': os.getenv('COREIOT_GATEWAY_CLIENT_ID', '').strip(),
            }
            if credentials['username'] and credentials['password']:
                self.coreiot_gateway = self._make_coreiot_gateway(**credentials)
                self.clients.append(self.coreiot_gateway)
            else:
                log.warning('missing CoreIoT ESP-NOW gateway credentials; outbox retained')

    def _make_coreiot_gateway(self, username, password, client_id):
        return EspNowGatewayDevice(
            self.coreiot_cfg, self.store, self.discovery, username, self.executor, self.slots,
            dest=self.discovery.coreiot_destination, password=password, client_id=client_id or None,
        )

    def update_coreiot_mqtt(self, params):
        credentials = {key: params.get(key) for key in ('client_id', 'username', 'password')}
        for key, value in credentials.items():
            if not isinstance(value, str) or '\x00' in value or len(value.encode('utf-8')) > 512:
                return {'ok': False, 'error': 'invalid_mqtt_credentials'}
            if key != 'password':
                credentials[key] = value.strip()
        if not credentials['username'] or not credentials['password']:
            return {'ok': False, 'error': 'invalid_mqtt_credentials'}
        with self.credential_lock:
            if self.stopping:
                return {'ok': False, 'error': 'gateway_stopping'}
            client = self._make_coreiot_gateway(**credentials)
            with self.store.tx() as db:
                db.execute("INSERT OR REPLACE INTO meta VALUES('coreiot_gateway_mqtt',?)", (dumps(credentials),))
            if self.coreiot_gateway:
                self.coreiot_gateway.stop()
                self.clients.remove(self.coreiot_gateway)
            self.coreiot_gateway = client
            self.clients.append(client)
            client.start()
        return {'ok': True, 'mqtt_saved': True}

    def start(self):
        with self.credential_lock:
            for c in self.clients: c.start()
    def stop(self):
        with self.credential_lock:
            self.stopping = True
            for c in self.clients: c.stop()
        self.executor.shutdown(wait=False,cancel_futures=True)
