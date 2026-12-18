"""Single serialized state machine. All pump starts pass through _start_pump."""
import logging, threading, time
from dataclasses import dataclass, field
from gateway.protocol import frame, command, now_ms, strict_int, ident, dumps, is_safety_rpc, pump_seconds, MAX_ESPNOW_PUMP_SECONDS

from ai.engine import CAT
from gateway.irrigation import calculate, validate_formula
log=logging.getLogger(__name__)
MAX_ESPNOW_MANUAL_PUMP_SECONDS = 100_000
DHT_LOSS_GRACE_SEC = 5

@dataclass
class Zone:
    spec: dict
    rev: int
    profile: dict
    mode: str='OFF'
    online: bool=False
    pump: bool|None=None
    fault: str=''
    estop: bool=False
    boot: str=''
    retired: set=field(default_factory=set)
    seq: int=-1
    data: dict|None=None
    seen: float=0
    sampled: float=0
    stopped: float=0
    deadline: float=0
    pump_requested_at: float=0
    dht_missing_until: float=0
    pending: dict|None=None
    last_read: float=-1e9
    last_cloud: float=-1e9
    last_stop: float=-1e9
    probability: float|None=None
    configured: bool=False
    interval_id: str|None=None
    interval_sent: float=-1e9
    sampled_ts: int=0
    stale_reported: bool=False
    control_barrier: float=-1e9
    anomaly: str=""
    formula: dict=field(default_factory=dict)
    remaining: int=0
    planned: int=0
    calculated_sec: float=0.0
    calculated_liters: float=0.0
    last_pump_time: int=0
    pump_source: str=''
    automation_paused: bool=False
    fresh_recovery_samples: int=0

class Gateway:
    def __init__(self,cfg,store,ai,send,destinations,clock=time.monotonic):
        self.cfg,self.store,self.ai,self.send,self.destinations,self.clock=cfg,store,ai,send,destinations,clock
        self.lock=threading.RLock(); self.cv=threading.Condition(self.lock)
        self.session=None; self.bridge_seen=0; self.requests={}; self.zones={}; self.platform_connected={}; self.ai_status=ai.status()
        self.display_samples = {}
        self.dynamic_zones = set()
        for spec in cfg['zones']:
            self.add_zone(spec)

    def add_zone(self, spec, *, dynamic=False):
        with self.lock:
            node=ident(spec['node_id'])
            if node in self.zones: raise ValueError('duplicate node')
            rev,saved=self.store.config(node,spec['profile'])
            z=Zone(spec,rev,{k:saved[k] for k in CAT},stopped=self.clock(),formula=validate_formula(saved.get('irrigation_formula',spec['irrigation_formula'])))
            with self.store.tx() as d:
                z.estop=bool(d.execute('SELECT 1 FROM meta WHERE key=?',('estop:'+node,)).fetchone())
            self.zones[node]=z
            if dynamic: self.dynamic_zones.add(node)

    def _queue(self,node,kind,body,priority=0,local_only=False):
        if node in self.dynamic_zones: return
        for dest in self.destinations:
            if local_only and dest!='local': continue
            self.store.enqueue(dest,node,kind,body,priority)
    def _snapshot(self,node):
        z=self.zones[node]
        return {**(z.data or {}), 'pump_state':z.pump if z.pump is not None else False, 'pump_state_known':z.pump is not None,
                'always_auto':bool(z.spec.get('espnow_mac')), 'pump_source':z.pump_source,
                'max_manual_pump_duration_sec':MAX_ESPNOW_MANUAL_PUMP_SECONDS if z.spec.get('espnow_mac') else z.spec['max_pump_duration_sec'],
                'sample_ts':z.sampled_ts, 'sensor_fresh':bool(z.data is not None and self.clock()-z.sampled<=self._idle_timeout(z,'sensor_stale_sec')), 'command_pending':bool(z.pending), 'pending_action':z.pending['action'] if z.pending else 'NONE', 'anomaly':z.anomaly or 'NONE', 'node_online':z.online,'bridge_online':self.session is not None,'mode':z.mode,'fault':z.fault or 'NONE','emergency_stop':z.estop,
                'irrigation_remaining_sec':z.remaining,'irrigation_planned_sec':z.planned,'irrigation_calculated_sec':z.calculated_sec,'irrigation_calculated_liters':z.calculated_liters,
                'config_revision':z.rev,'commissioned':z.spec['commissioned'],'ai_probability':z.probability if z.probability is not None else -1.,
                **{f'platform_{dest}_connected':self.platform_connected.get((dest,node),False) for dest in self.destinations}, **self.ai_status}
    def _telemetry(self,node,values=None,priority=0,local_only=False,*,sample=False):
        values = self._snapshot(node) if values is None else values
        if self.zones[node].spec.get('espnow_mac') and not sample:
            values = {key: value for key, value in values.items()
                      if key not in ('temperature', 'air_humidity', 'soil_moisture', 'sample_ts')}
        self._queue(node,'telemetry',{'ts':now_ms(),'values':values},priority,local_only)
    def _attributes(self,node):
        z=self.zones[node]
        self._queue(node,'attributes',{**z.profile,'irrigation_formula':z.formula,'config_revision':z.rev,'zone_id':z.spec['zone_id'], 'sensor_interval_sec':z.spec['sensor_interval_sec'], 'max_pump_duration_sec':z.spec['max_pump_duration_sec']},1)
    def event(self,node,kind,message):
        body={'event_type':kind,'event_message':str(message)[:250],'event_ts':now_ms()}
        self.store.history(node,'event',body); self._telemetry(node,{**self._snapshot(node),**body},2)
    def initialize(self):
        with self.lock:
            for n in self.zones: self._attributes(n); self._telemetry(n,priority=1)
    def ai_update(self,info):
        with self.lock:
            self.ai_status=info
            self.store.history('_gateway','ai_training',info)
            for n,z in self.zones.items():
                z.probability=None
                z.remaining=0
                if info['ai_status']!='READY' and z.mode=='AUTO' and (not z.spec.get('espnow_mac') or z.pump_source=='ai'):
                    z.mode='OFF'; self._stop(n,'ai_unavailable',force=True)
                self.event(n,'ai_'+info['ai_status'].lower(),info.get('ai_error',info['ai_status']))
    def _reset_link(self,reason):
        self.session=None
        for n,z in self.zones.items():
            z.remaining=0; z.planned=0; z.online=False; z.pump=None; z.data=None; z.sampled=0; z.sampled_ts=0; z.pending=None; z.configured=False; z.interval_id=None; z.mode='OFF'; z.fault=reason; z.stopped=self.clock(); z.deadline=0; z.probability=None
            z.pump_source=''
            z.dht_missing_until=0
            self.event(n,'link_lost',reason)
        for r in self.requests.values():
            if r['result'] is None: r['result']={'ok':False,'error':reason}
        self.cv.notify_all()
    def bridge_status(self,message):
        with self.lock:
            session=ident(message['session']); ts=message['ts']; online=message['online']
            if message.get('simulation') is not self.cfg.get('simulation_only',False):
                if self.session: self._reset_link('bridge_mode_mismatch')
                return
            if type(online) is not bool or type(ts) is not int or abs(now_ms()-ts)>self.cfg['bridge_timeout_sec']*1000: return
            if not online:
                if self.session==session: self._reset_link('bridge_offline')
                return
            if self.session != session:
                if self.session: self._reset_link('bridge_session_changed')
                self.session=session
                for n,z in self.zones.items():
                    z.online=False; z.mode='OFF'; z.pump=None; z.pending=None; z.configured=False; z.interval_id=None; z.fault='awaiting_node'; z.stopped=self.clock()
                    if not z.spec.get('espnow_mac'):
                        self._stop(n,'bridge_startup',force=True)
            self.bridge_seen=self.clock()
    def _emit(self,n,action,**params):
        if self.session is None: return None
        mac = self.zones[n].spec.get('espnow_mac')
        if mac: params['mac'] = mac
        c=command(n,action,self.session,ttl_ms=self.cfg['command_ttl_ms'],**params)
        if not self.send(c): return None
        self.store.history(n,'command',c); return c
    def _stop(self,n,reason,force=False):
        z=self.zones[n]; now=self.clock()
        if not force and now-z.last_stop<2: return
        z.last_stop=now
        z.remaining=0
        z.dht_missing_until=0
        c=self._emit(n,'PUMP_OFF')
        if c: z.pending={'id':c['command_id'],'action':'PUMP_OFF','until':now+self.cfg['ack_timeout_sec']}
        else: z.pending=None; z.mode='OFF'; z.fault='stop_unconfirmed'
        z.deadline=0; z.stopped=now
        self.store.history(n,'stop',{'reason':reason,'sent':bool(c)})
    def _trip(self,n,reason):
        z=self.zones[n]; changed=z.fault!=reason or z.mode!='OFF'
        z.remaining=0; z.mode='OFF'; z.fault=reason; z.control_barrier=self.clock()
        z.fresh_recovery_samples=0
        if changed or (z.pump is True and not z.pending): self._stop(n,reason,force=changed)
        if changed: self.event(n,'safety_fault',reason)
    def _pump_state(self,n,state):
        z=self.zones[n]; old=z.pump; z.pump=state
        stopping=z.pending and z.pending['action']=='PUMP_OFF'
        if state is False and not (z.pending and z.pending['action']=='PUMP_ON'):
            z.pump_source=''
            z.dht_missing_until=0
        if old is not state:
            if not state: z.stopped=self.clock(); z.deadline=0
            elif z.deadline==0 and not stopping: self._trip(n,'unexpected_pump_on')
            self.event(n,'pump_on' if state else 'pump_off','device reported state')
        if state and not stopping and (z.mode=='OFF' or z.estop): self._trip(n,'unexpected_pump_on')
    def _idle_timeout(self, zone, key):
        timeout = zone.spec[key]
        if zone.spec.get('espnow_mac'):
            timeout += zone.spec['sensor_interval_sec']
        return timeout

    def _eligible(self,n,source):
        z=self.zones[n]; now=self.clock(); s=z.spec
        if not s['commissioned']: return 'not_commissioned'
        if self.session is None or now-self.bridge_seen>self.cfg['bridge_timeout_sec'] or not z.online or now-z.seen>self._idle_timeout(z,'offline_timeout_sec'): return 'offline'
        if z.estop or z.fault: return z.fault or 'emergency_stop'
        if z.pending or z.pump is not False: return 'pump_busy_or_unknown'
        if z.data is None or now-z.sampled>self._idle_timeout(z,'sensor_stale_sec'): return 'stale_sensor'
        if source=='ai' and z.data['soil_moisture']>=s['hard_wet_limit']: return 'soil_too_wet'
        if source=='ai' and now-z.stopped<max(s['min_rest_sec'],s['soak_time_sec']): return 'cooldown'
        return None
    def _start_pump(self,n,duration,source,*,limits=None):
        z=self.zones[n]; s=z.spec
        always_auto=bool(s.get('espnow_mac'))
        if not always_auto and z.mode!=('AUTO' if source=='ai' else 'MANUAL'): return {'ok':False,'error':'wrong_mode'}
        if always_auto and z.automation_paused: return {'ok':False,'error':'automation_paused'}
        if source!='ai' and z.pump_source=='ai' and (z.pump is True or z.pending):
            return {'ok':False,'error':'pump_busy_auto','status':'pump_busy_auto'}
        why=self._eligible(n,source)
        if why: return {'ok':False,'error':why}
        max_duration,hourly_limit=limits or (s['max_pump_duration_sec'],s['max_pump_sec_per_hour'])
        if always_auto and source=='manual':
            max_duration=MAX_ESPNOW_MANUAL_PUMP_SECONDS
            if type(duration) is int and duration>max_duration:
                return {'ok':False,'error':'pump_time_exceeds_limit','max_pump_duration_sec':max_duration}
        duration=strict_int(duration,1,max_duration)
        if always_auto: hourly_limit=None
        if not self.store.reserve(n,duration,hourly_limit): return {'ok':False,'error':'hourly_limit'}
        sent_at_ms = now_ms()
        c=self._emit(n,'PUMP_ON',duration_sec=duration)
        if not c:
            self._trip(n,'pump_send_unconfirmed'); return {'ok':False,'error':'send_failed'}
        now=self.clock(); z.pump_requested_at=now; z.deadline=now+duration+self.cfg['ack_timeout_sec']
        z.pump_source=source
        if always_auto: z.mode='AUTO'
        z.pending={'id':c['command_id'],'action':'PUMP_ON','until':now+self.cfg['ack_timeout_sec'],'duration_sec':duration}
        if always_auto and source=='manual':
            z.pending['sent_at_ms'] = sent_at_ms
        self.event(n,'pump_requested',f'{source}: {duration}s; awaiting ACK')
        return {'ok':True,'status':'accepted','command_id':c['command_id']}
    def _record_ai_anomaly(self, node, detail):
        zone = self.zones[node]
        if detail != zone.anomaly:
            zone.anomaly = detail
            self.event(node, 'ai_input_rejected', detail)

    def _auto(self,n):
        z=self.zones[n]; s=z.spec
        always_auto=bool(s.get('espnow_mac'))
        try:
            p,want=self.ai.predict(z.profile,z.data); volume, raw, seconds = calculate(p,z.formula); z.probability=p
        except Exception as e:
            z.probability=None; z.calculated_sec=0.; z.calculated_liters=0.
            self._record_ai_anomaly(n, str(e)[:160])
            if z.mode=='AUTO' and (not always_auto or z.pump_source=='ai'):
                self._trip(n,'ai_or_input_invalid')
            return
        if z.anomaly: z.anomaly=''; self.event(n,'input_recovered','valid model inputs')
        z.calculated_sec=raw; z.calculated_liters=volume
        self.store.history(n,'prediction',{'probability':p,'irrigate':p>0.5,'revision':z.rev,'volume_l':volume,'duration_sec':raw})
        if always_auto:
            if z.automation_paused or z.pump_source=='manual' or not s['commissioned'] or z.fault or z.estop:
                return
            if z.pump is False and not z.pending: z.mode='AUTO'
        if z.mode!='AUTO': return
        if z.data['soil_moisture']>=s['target_soil_moisture'] or p<=0.5:
            z.remaining=0
            if z.pump is True or (z.pending and z.pending['action']=='PUMP_ON'): self._stop(n,'target_or_no_need',force=True)
            return
        # Only freshly received samples after cooldown can start a pulse.
        if self._eligible(n,'ai'): return
        if not z.remaining:
            z.planned=seconds if always_auto else min(seconds,s['max_pump_sec_per_hour'])
            z.remaining=z.planned
            if not z.remaining: return
            self.event(n,'irrigation_plan',f'calculated={raw:.3f}s; budget={z.planned}s')
        duration=min(z.remaining,s['max_pump_duration_sec'])
        if duration==0: return
        result=self._start_pump(n,duration,'ai')
        if result['ok']:
            z.remaining-=duration
        else:
            z.remaining=0
            self.event(n,'irrigation_cancelled',result['error'])
    def _observe_espnow_response(self, node, zone, frame, stamp, now):
        callback = getattr(self, 'espnow_latency', None)
        if callback is None:
            return
        if frame['type'] == 'ack':
            request = zone.pending
            if not request or frame['command_id'] != request['id']:
                return
            operation = 'pump'
        elif frame['type'] in ('telemetry', 'heartbeat'):
            request = self.requests.get(frame.get('request_id'))
            if not request or request['node'] != node or request['result'] is not None:
                return
            operation = 'read'
        else:
            return
        sent_at = request.get('sent_at_ms')
        if sent_at is not None and stamp >= sent_at and now <= request['until']:
            request.pop('sent_at_ms')
            callback(zone.spec['espnow_mac'], operation, stamp - sent_at, stamp)

    def receive(self,envelope,*,espnow=False):
        with self.lock:
            if envelope.get('session')!=self.session or self.session is None: return
            ts=envelope.get('ts')
            if type(ts) is not int or abs(now_ms()-ts)>self.cfg['max_frame_age_sec']*1000: return
            raw=envelope['frame']; n=raw.get('node_id')
            if n not in self.zones: return
            z=self.zones[n]
            if bool(z.spec.get('espnow_mac')) != espnow: return
            try: f=frame(raw)
            except (ValueError,KeyError,TypeError): self._trip(n,'invalid_sensor_frame'); return
            boot=f['boot_id']; seq=f['seq']; now=self.clock()
            if boot in z.retired or (boot==z.boot and seq<=z.seq): return
            if not self.store.accept(n,boot,seq): return
            if espnow:
                self._observe_espnow_response(n, z, f, ts, now)
            if z.boot and z.boot!=boot:
                z.retired.add(z.boot); z.mode='OFF'; z.data=None; z.fault='node_reboot'; z.pending=None; z.configured=False; z.interval_id=None; z.deadline=0; self._stop(n,'node_reboot',force=True)
            was=z.online; z.boot=boot; z.seq=seq; z.seen=now; z.online=True
            if not was:
                self.event(n,'node_online','device available'); self._stop(n,'node_online',force=True)
            t=f['type']; state=f['data']['pump_state'] if t=='telemetry' else f.get('pump_state')
            if type(state) is bool: self._pump_state(n,state)
            if t=='ack':
                if f['command_id']==z.interval_id:
                    z.configured=f['success']; z.interval_id=None
                    return
                pend=z.pending
                if pend and f['command_id']==pend['id']:
                    z.pending=None
                    expected=pend['action']=='PUMP_ON'
                    if not f['success'] or state is not expected: self._trip(n,'command_rejected')
                    elif expected: z.last_pump_time=pend['duration_sec']
                    elif not expected and z.fault in ('awaiting_node','bridge_offline','bridge_session_changed','node_reboot','node_offline',''):
                        z.fault=''
                    self.event(n,'command_ack',f"{pend['action']} success={f['success']}")
                return
            if t=='error': self._trip(n,'device_error'); self.event(n,'device_error',f['message']); return
            if z.dht_missing_until and now>=z.dht_missing_until:
                self._trip(n,'stale_sensor')
            if espnow and t=='heartbeat':
                z.fresh_recovery_samples=0
                if f.get('missing_sensors'):
                    self._record_ai_anomaly(n, 'missing sensor values: ' + ', '.join(f['missing_sensors']))
                soil = f.get('soil_moisture')
                if (soil is not None and z.pump is True and z.mode!='OFF' and not z.pending
                        and not z.fault and not z.estop and now<z.deadline):
                    if z.pump_source=='ai' and soil>=z.spec['hard_wet_limit']:
                        self._trip(n,'soil_too_wet')
                    elif not z.dht_missing_until:
                        z.dht_missing_until=now+DHT_LOSS_GRACE_SEC
                    return
                z.data=None; z.sampled_ts=0; z.probability=None; z.calculated_liters=0.; z.calculated_sec=0.
                if z.mode!='OFF' or z.pump is True or (z.pending and z.pending['action']=='PUMP_ON'):
                    self._trip(n,'stale_sensor')
                return
            if t!='telemetry': return
            z.dht_missing_until=0
            if now-z.sampled>self._idle_timeout(z,'sensor_stale_sec'): z.fresh_recovery_samples=0
            z.data=f['data']; z.sampled=now; z.sampled_ts=ts; z.stale_reported=False; self.store.history(n,'telemetry',f)
            if espnow: z.configured=True
            if not z.configured and now-z.interval_sent>=10:
                c=self._emit(n,'SET_INTERVAL',interval_sec=z.spec['sensor_interval_sec']); z.interval_sent=now
                if c: z.interval_id=c['command_id']
            request_id=f.get('request_id'); r=self.requests.get(request_id)
            fresh_request=bool(r and r['node']==n and r['result'] is None and now<=r['until'])
            eligible_sample = not request_id or (fresh_request and r['created']>=z.control_barrier)
            if espnow and eligible_sample and z.fault=='stale_sensor' and z.pump is False and not z.pending:
                z.fresh_recovery_samples+=1
                if z.fresh_recovery_samples>=2:
                    z.fault=''
                    self.event(n,'sensor_recovered','fresh authenticated telemetry and confirmed pump OFF')
            # An expired/unknown on-demand sample cannot cause actuation.
            if eligible_sample: self._auto(n)
            if not espnow:
                self._telemetry(n,priority=2 if fresh_request else 0,local_only=not fresh_request)
            if fresh_request:
                r['result']={'ok':True,'node_id':n,'data':dict(z.data),'request_id':request_id}; self.cv.notify_all()
            if z.pump_source!='manual' and z.mode=='AUTO' and z.fault=='' and z.data['soil_moisture']>=z.spec['hard_wet_limit'] and z.pump is True: self._trip(n,'soil_too_wet')
            return r['result'] if fresh_request else None
    def tick(self):
        with self.lock:
            now=self.clock()
            if self.session and now-self.bridge_seen>self.cfg['bridge_timeout_sec']: self._reset_link('bridge_timeout')
            for n,z in self.zones.items():
                offline_timeout = z.spec['offline_timeout_sec'] if z.pump is True else self._idle_timeout(z,'offline_timeout_sec')
                if z.online and now-z.seen>offline_timeout:
                    z.online=False; z.pump=None; z.data=None; z.sampled_ts=0; self._trip(n,'node_offline')
                if z.pending and now>z.pending['until']:
                    action=z.pending['action']; z.pending=None; self._trip(n,'ack_timeout_'+action.lower())
                if z.deadline and now>z.deadline: self._trip(n,'pump_deadline')
                if z.dht_missing_until and now>=z.dht_missing_until: self._trip(n,'stale_sensor')
                if z.online and z.data is not None and now-z.sampled>self._idle_timeout(z,'sensor_stale_sec') and not z.stale_reported:
                    z.stale_reported=True
                    if z.mode!='OFF': self._trip(n,'stale_sensor')
                    else: self.event(n,'stale_sensor','no fresh sensor sample')
                active_sample = max(z.sampled,z.pump_requested_at) if z.spec.get('espnow_mac') else z.sampled
                if (z.pump is True or (z.pending and z.pending['action']=='PUMP_ON')) and (z.data is None or now-active_sample>z.spec['sensor_stale_sec']): self._trip(n,'stale_sensor')
                if z.pump is True and z.mode=='OFF' and not z.pending: self._stop(n,'retry_stop')
                if n not in self.dynamic_zones and not z.spec.get('espnow_mac') and now-z.last_cloud>=self.cfg['cloud_interval_sec']:
                    z.last_cloud=now
                    for dest in self.destinations:
                        if dest!='local': self.store.enqueue(dest,n,'telemetry',{'ts':now_ms(),'values':self._snapshot(n)})
            for k,r in list(self.requests.items()):
                if now>r['until'] and r['result'] is None: r['result']={'ok':False,'error':'read_timeout'}; self.cv.notify_all()
                if now>r['until']+60: del self.requests[k]
    def _read_begin(self,n):
        z=self.zones[n]; now=self.clock()
        if not self.session or (not z.online and not z.spec.get('espnow_mac')): return None,{'ok':False,'error':'offline'}
        if now-z.last_read<self.cfg['read_min_interval_sec']: return None,{'ok':False,'error':'rate_limited'}
        sent_at_ms = now_ms()
        c=self._emit(n,'READ_SENSORS')
        if not c: return None,{'ok':False,'error':'send_failed'}
        z.last_read=now; k=c['command_id']; self.requests[k]={'node':n,'created':now,'until':now+self.cfg['read_timeout_sec'],'result':None,'sent_at_ms':sent_at_ms}
        return k,None
    def read_many(self,nodes):
        with self.cv:
            results={}; pending={}
            for n in nodes:
                k,error=self._read_begin(n)
                if error: results[n]=error
                else: pending[n]=k
            deadline=time.monotonic()+self.cfg['read_timeout_sec']
            while pending:
                for n,k in list(pending.items()):
                    r=self.requests[k]
                    if r['result'] is not None: results[n]=r['result']; del pending[n]
                remain=deadline-time.monotonic()
                if not pending or remain<=0: break
                self.cv.wait(remain)
            for n,k in pending.items():
                self.requests[k]['result']={'ok':False,'error':'read_timeout'}; results[n]=self.requests[k]['result']
            return results
    def rpc(self,n,method,params,source,received=None):
        if method == 'setPumpTime':
            params = {'pump_time': pump_seconds(params)}
        if not isinstance(params,dict): raise ValueError('params must be object')
        if n not in self.zones: return {'ok':False,'error':'unknown_node'}
        if method=='readSensors': return self.read_many([n])[n]
        if method=='readAllSensors':
            results=self.read_many(list(self.zones)); return {'ok':all(x['ok'] for x in results.values()),'results':results}
        with self.lock:
            z=self.zones[n]
            safety=is_safety_rpc(method,params)
            if not safety and received is not None and received<z.control_barrier and method not in ('getStatus','getOptions','getHistory'): return {'ok':False,'error':'superseded_by_stop'}
            if safety: z.control_barrier=self.clock()
            if method=='getStatus':
                result = {'ok':True, **self._snapshot(n), **z.profile, 'irrigation_formula':dict(z.formula)}
                sample = self.display_samples.get(n)
                if sample:
                    result['display_sample'] = {
                        **sample, 'fresh': self.session == sample['session']
                        and self.clock() - sample['received'] <= self._idle_timeout(z,'sensor_stale_sec')
                    }
                    del result['display_sample']['session']
                    del result['display_sample']['received']
                return result
            if method=='getOptions': return {'ok':True,'options':self.ai.categories,'revision':z.rev,'profile':z.profile,'irrigation_formula':dict(z.formula), 'combinations':self.ai.supported_profiles()}
            if method=='getHistory':
                rows=self.store.recent(n,'telemetry',40)
                return {'ok':True,'samples':[{'ts':r['ts'],**r['body']['data']} for r in rows], 'events':self.store.recent(n,'event',15)}
            if method=='emergencyStop':
                z.estop=True; z.mode='OFF'; z.fault='emergency_stop'
                with self.store.tx() as d: d.execute('INSERT OR REPLACE INTO meta VALUES(?,?)',('estop:'+n,'1'))
                self._stop(n,'emergency_stop',force=True); self.event(n,'emergency_stop',source)
            elif method=='resetSafety':
                if source!='local': return {'ok':False,'error':'local_only'}
                if not z.online or z.pump is not False or z.pending: return {'ok':False,'error':'pump_not_confirmed_off'}
                z.estop=False; z.fault=''; z.mode='OFF'; z.stopped=self.clock()
                with self.store.tx() as d: d.execute('DELETE FROM meta WHERE key=?',('estop:'+n,))
            elif method=='setMode':
                mode=params.get('mode')
                if mode not in ('OFF','MANUAL','AUTO'): raise ValueError('invalid mode')
                if mode!='OFF' and z.spec.get('espnow_mac'): return {'ok':False,'error':'always_auto'}
                if mode=='OFF': z.mode='OFF'; self._stop(n,'mode_off',force=True)
                else:
                    if z.mode==mode: return {'ok':True,'mode':mode}
                    if not z.spec['commissioned'] or z.estop or z.fault or not z.online or z.pump is not False or z.pending or z.data is None or self.clock()-z.sampled>z.spec['sensor_stale_sec']: return {'ok':False,'error':'not_safe_to_arm'}
                    if mode=='AUTO' and not self.ai.validate_profile(z.profile): return {'ok':False,'error':'ai_or_profile_not_ready'}
                    if mode=='AUTO' and z.spec.get('espnow_mac') and z.probability is None:
                        return {'ok':False,'error':'ai_or_input_invalid'}
                    z.remaining=0; z.mode=mode
                self.event(n,'mode_changed',f'{source}: {mode}')
            elif method=='pumpOn': return self._start_pump(n,params.get('duration_sec'),'manual')
            elif method=='setPumpTime':
                seconds = params['pump_time']
                max_duration=z.spec.get('max_timed_pump_duration_sec',z.spec['max_pump_duration_sec'])
                hourly_limit=z.spec.get('max_timed_pump_sec_per_hour',z.spec['max_pump_sec_per_hour'])
                if z.spec.get('espnow_mac') and seconds and z.pump_source=='ai' and (z.pump is True or z.pending):
                    return {'ok':False,'error':'pump_busy_auto','status':'pump_busy_auto'}
                if z.spec.get('espnow_mac'):
                    if seconds > MAX_ESPNOW_PUMP_SECONDS:
                        return {'ok':False,'error':'duration_not_supported','max_pump_duration_sec':MAX_ESPNOW_MANUAL_PUMP_SECONDS}
                    max_duration=MAX_ESPNOW_MANUAL_PUMP_SECONDS
                if seconds > max_duration:
                    return {'ok':False,'error':'pump_time_exceeds_limit','max_pump_duration_sec':max_duration}
                if seconds:
                    return {**self._start_pump(n,seconds,'manual',limits=(max_duration,hourly_limit)), 'pump_time':seconds}
                z.mode='OFF'
                self._stop(n,'manual_stop',force=True)
                self.event(n,'stop_requested',source)
                return {'ok':True,'status':'stop_requested','pump_time':0}
            elif method=='pumpOff': self._stop(n,'manual_stop',force=True); z.mode='OFF'; self.event(n,'stop_requested',source)
            elif method=='setPlantProfile':
                if type(params.get('revision')) is not int or params['revision']!=z.rev: return {'ok':False,'error':'revision_conflict','revision':z.rev,'profile':z.profile,'irrigation_formula':dict(z.formula)}
                p={k:params[k] for k in CAT}
                if any(not isinstance(v,str) for v in p.values()) or not self.ai.validate_profile(p): return {'ok':False,'error':'unknown_profile_or_ai_not_ready'}
                self.store.save_config(n,z.rev+1,{**p,'irrigation_formula':z.formula}); z.rev+=1; z.profile=p; z.probability=None
                z.mode='OFF'; self._stop(n,'profile_changed',force=True); self._attributes(n); self.event(n,'profile_changed',source)
                return {'ok':True,'revision':z.rev,'profile':p}
            elif method=='setIrrigationFormula':
                if source not in ('local','coreiot','thingsboard_cloud'): return {'ok':False,'error':'invalid_source'}
                if type(params.get('revision')) is not int or params['revision']!=z.rev: return {'ok':False,'error':'revision_conflict','revision':z.rev,'irrigation_formula':dict(z.formula)}
                formula=validate_formula(params.get('irrigation_formula'))
                z.mode='OFF'; z.control_barrier=self.clock(); self._stop(n,'formula_changed',force=True)
                self.store.save_config(n,z.rev+1,{**z.profile,'irrigation_formula':formula}); z.rev+=1; z.formula=formula
                z.probability=None; z.planned=0; z.calculated_sec=0.; z.calculated_liters=0.
                self._attributes(n); self.event(n,'irrigation_formula_changed',source)
                return {'ok':True,'revision':z.rev,'irrigation_formula':dict(z.formula)}
            elif method=='retrainAI':
                if source!='local': return {'ok':False,'error':'local_only'}
                if not self.ai.start(): return {'ok':False,'error':'already_training'}
                for k,v in self.zones.items():
                    if v.mode=='AUTO' and (not v.spec.get('espnow_mac') or v.pump_source=='ai'):
                        v.mode='OFF'; self._stop(k,'retraining',force=True)
                return {'ok':True,'status':'training'}
            elif method=='sendNotification': self.event(n,'user_notification',source)
            elif method=='syncNow': self._telemetry(n,priority=2)
            else: return {'ok':False,'error':'unknown_method'}
            self._telemetry(n,priority=1); return {'ok':True,'mode':z.mode,'pump_state_known':z.pump is not None}
