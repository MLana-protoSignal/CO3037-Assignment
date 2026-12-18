import copy, threading, time
from pathlib import Path
import pytest
from gateway.config import load
from gateway.core import Gateway
from gateway.protocol import now_ms, loads, frame, valid_command, command
from gateway.storage import Store
from simulator.device import Node
from ai.engine import CAT

class Clock:
    def __init__(self): self.t=100.
    def __call__(self): return self.t
    def advance(self,n): self.t+=n
class FakeAI:
    categories={}
    def __init__(self): self.ready=True
    def status(self): return {'ai_status':'READY' if self.ready else 'FAILED'}
    def predict(self,p,d):
        if not self.ready: raise ValueError('AI not ready')
        return (.99,True) if d['soil_moisture']<50 else (.01,False)
    def validate_profile(self,p): return self.ready and set(p)==set(CAT) and p['crop ID']!='unknown'
    def supported_profiles(self): return []
    def start(self): self.ready=False; return True
class Harness:
    def __init__(self, db=':memory:'):
        self.cfg=load('config/demo.yaml'); self.cfg['read_timeout_sec']=1; self.clock=Clock(); self.store=Store(db); self.ai=FakeAI(); self.commands=[]
        self.g=Gateway(self.cfg,self.store,self.ai,self.send,['local','coreiot','thingsboard_cloud'],self.clock); self.session='session1'; self.nodes={}
        for spec in self.cfg['zones']:
            n=spec['node_id']; self.nodes[n]=Node(n,spec['sensor_interval_sec'],self.receive,self.clock)
        self.n='node_01'; self.g.initialize(); self.status(); self.nodes[self.n].telemetry(); self.flush()
    @property
    def z(self): return self.g.zones[self.n]
    def status(self,online=True): self.g.bridge_status({'session':self.session,'ts':now_ms(),'online':online,'simulation':True})
    def send(self,c): self.commands.append(c); return True
    def receive(self,f): self.g.receive({'session':self.session,'ts':now_ms(),'frame':copy.deepcopy(f)})
    def flush(self,drop_ack=False):
        count=0
        while self.commands:
            count+=1; assert count<30
            c=self.commands.pop(0); self.nodes[c['target']].command(c,drop_ack)
    def advance(self,s,telemetry=True):
        self.clock.advance(s); self.status()
        if telemetry: self.nodes[self.n].telemetry(); self.flush()
        self.g.tick()
    def rpc(self,m,p=None,source='local',**kwargs): return self.g.rpc(self.n,m,p or {},source,**kwargs)
    def arm(self,mode='AUTO'):
        self.advance(11); assert self.z.fault=='', self.z.fault; assert self.z.pump is False; assert self.rpc('setMode',{'mode':mode})['ok']
    def start(self,mode='AUTO'):
        self.arm(mode)
        if mode=='AUTO': self.nodes[self.n].telemetry()
        else: assert self.rpc('pumpOn',{'duration_sec':5})['ok']
        assert self.z.pending and self.z.pending['action']=='PUMP_ON'
        self.flush(); assert self.z.pump is True and not self.z.pending

@pytest.fixture
def h(): return Harness()

def test_startup_off_and_confirmed(h):
    assert h.z.pump is False and h.z.mode=='OFF' and not h.z.fault and h.z.configured
    assert not h.rpc('pumpOn',{'duration_sec':5})['ok']

def test_auto_cycle_and_cooldown(h):
    h.start(); h.clock.advance(15.1); h.status(); h.nodes[h.n].tick(); h.flush(); assert h.z.pump is False
    h.nodes[h.n].telemetry(); assert not any(c['action']=='PUMP_ON' for c in h.commands)
    h.advance(11); assert h.nodes[h.n].pump or h.z.pump

def test_manual_limits(h):
    h.arm('MANUAL')
    with pytest.raises(ValueError): h.rpc('pumpOn',{'duration_sec':100})
    with pytest.raises(ValueError): h.rpc('pumpOn',{'duration_sec':True})
    h.nodes[h.n].soil=90; h.nodes[h.n].telemetry()
    assert h.rpc('pumpOn',{'duration_sec':5})['ok']
    h.flush()
    h.nodes[h.n].telemetry()
    assert h.z.pump is True and h.z.fault==''

def test_auto_stops_on_wet_soil(h):
    h.start()
    h.nodes[h.n].soil=90; h.nodes[h.n].telemetry()
    assert h.z.mode=='OFF' and h.z.fault=='soil_too_wet'
    h.flush()
    assert h.z.pump is False

def test_no_uncommissioned_actuation(h):
    h.z.spec['commissioned']=False; h.advance(11); assert h.rpc('setMode',{'mode':'MANUAL'})['error']=='not_safe_to_arm'

def test_manual_can_start_during_auto_cooldown(h):
    assert h.rpc('setMode',{'mode':'MANUAL'})['ok']
    assert h.rpc('setPumpTime',{'pump_time':5})['ok']
    h.flush()
    assert h.z.pump is True

def test_ack_timeout_stops(h):
    h.arm('MANUAL'); assert h.rpc('pumpOn',{'duration_sec':5})['ok']; c=h.commands.pop(0)
    # command might have reached actuator, but ACK/status were lost
    h.clock.advance(6); h.status(); h.g.tick()
    assert h.z.mode=='OFF' and 'ack_timeout' in h.z.fault and any(c['action']=='PUMP_OFF' for c in h.commands)

def test_link_loss_does_not_claim_off(h):
    h.start(); h.clock.advance(9); h.g.tick(); assert h.z.mode=='OFF' and h.z.pump is None and h.g.session is None
    snap=h.rpc('getStatus'); assert snap['pump_state_known'] is False
    h.clock.advance(7); h.nodes[h.n].tick(); assert not h.nodes[h.n].pump # autonomous timer

def test_simulation_mode_mismatch(h):
    h.g.bridge_status({'session':'other','ts':now_ms(),'online':True,'simulation':False}); assert h.g.session is None and h.z.mode=='OFF'

def test_estop_persists(tmp_path):
    path=str(tmp_path/'g.db'); x=Harness(path); x.start(); x.rpc('emergencyStop'); x.flush(); assert x.z.estop and not x.z.pump
    y=Gateway(x.cfg,Store(path),x.ai,lambda _:True,['local'],x.clock); assert y.zones[x.n].estop
    assert x.rpc('resetSafety',source='coreiot')['error']=='local_only'
    assert x.rpc('resetSafety')['ok']; assert x.z.mode=='OFF'

def test_read_now_causes_auto_only_if_mode_auto(h):
    h.arm(); result={}
    th=threading.Thread(target=lambda:result.update(h.rpc('readSensors'))); th.start()
    for _ in range(50):
        if h.commands: break
        time.sleep(.01)
    assert h.commands[0]['action']=='READ_SENSORS'; h.flush(); th.join(2)
    assert result['ok'] and result['request_id'] and h.z.pump is True
    assert h.rpc('readSensors')['error']=='rate_limited'

def test_read_timeout_late_sample_no_auto(h):
    h.arm(); result=h.rpc('readSensors'); assert not result['ok'] and result['error']=='read_timeout'
    h.flush(); assert not h.z.pump

def test_read_all_partial(h):
    result={}; th=threading.Thread(target=lambda:result.update(h.rpc('readAllSensors'))); th.start()
    for _ in range(50):
        if h.commands: break
        time.sleep(.01)
    h.flush(); th.join(2); assert 'results' in result and result['results']['node_01']['ok']

def test_profile_compare_and_swap(h):
    p={**h.z.profile,'revision':0,'Seedling Stage':'Germination'}
    assert h.rpc('setPlantProfile',p,'coreiot')['revision']==1; h.flush()
    assert h.rpc('setPlantProfile',p)['error']=='revision_conflict'; assert h.z.mode=='OFF'
    rev,saved=h.store.config(h.n,{}); assert rev==1 and saved['Seedling Stage']=='Germination'

def test_failed_training_manual_allowed(h):
    h.ai.ready=False; h.g.ai_update(h.ai.status()); h.advance(11)
    assert h.rpc('setMode',{'mode':'AUTO'})['error']=='ai_or_profile_not_ready'; assert h.rpc('setMode',{'mode':'MANUAL'})['ok']
    assert h.rpc('pumpOn',{'duration_sec':5})['ok']

def test_duplicate_sequence_ignored(h):
    node=h.nodes[h.n]; seq=node.seq+1; f={'version':1,'type':'telemetry','node_id':h.n,'boot_id':node.boot,'seq':seq,'data':{'temperature':30,'air_humidity':60,'soil_moisture':20,'pump_state':False}}
    h.receive(f); before=len(h.store.recent(h.n,'telemetry')); h.receive(f); assert len(h.store.recent(h.n,'telemetry'))==before

def test_invalid_data_trips(h):
    h.arm(); node=h.nodes[h.n]; h.receive({'version':1,'type':'telemetry','node_id':h.n,'boot_id':node.boot,'seq':node.seq+1,'data':{'temperature':30,'air_humidity':101,'soil_moisture':20,'pump_state':False}})
    assert h.z.mode=='OFF' and h.z.fault=='invalid_sensor_frame'

def test_node_reboot_disarms(h):
    h.arm(); node=h.nodes[h.n]; node.boot='newboot'; node.seq=0; node.telemetry(); h.flush(); assert h.z.mode=='OFF' and h.z.pump is False

def test_hourly_limit_durable(tmp_path):
    path=str(tmp_path/'g.db'); a=Store(path); assert a.reserve('n',20,30); assert not Store(path).reserve('n',11,30); assert Store(path).reserve('n',10,30)

def test_outbox_dest_independent_and_bounded(tmp_path):
    p=str(tmp_path/'g.db'); s=Store(p,limit=3)
    for dest in ('local','coreiot'):
        s.enqueue(dest,'n','telemetry',{'ts':1,'values':{'v':1}},2)
        for i in range(3): s.enqueue(dest,'n','telemetry',{'ts':i,'values':{'v':i}})
    s=Store(p,limit=3); assert s.pending()=={'coreiot':3,'local':3}; row=s.peek('local','n'); assert row['priority']==2; s.ack(row['id']); assert s.pending()['coreiot']==3
    assert s.accept_rpc('local:n','abc'); assert not Store(p).accept_rpc('local:n','abc')

def test_protocol_validation_and_expiry():
    for raw in [b'{"a":NaN}',b'{"a":1,"a":2}',b'[]',b' '*4097]:
        with pytest.raises(ValueError): loads(raw)
    c=command('node_01','PUMP_ON','s',duration_sec=4); assert valid_command(c,'s')
    with pytest.raises(ValueError): valid_command(c,'x')
    c['expires_at_ms']=now_ms()-1
    with pytest.raises(ValueError): valid_command(c,'s')

def test_simulator_does_not_extend_duplicate_pulse():
    clock=Clock(); n=Node('node_01',10,lambda _:True,clock); c=command('node_01','PUMP_ON','s',duration_sec=5); n.command(c); clock.advance(4); n.command(c); clock.advance(2); n.tick(); assert not n.pump

def test_stop_barrier(h):
    h.arm(); earlier=h.clock()-1; h.rpc('pumpOff'); h.flush(); assert h.rpc('setMode',{'mode':'AUTO'},received=earlier)['error']=='superseded_by_stop'

def test_rpc_freshness_and_nonce():
    from gateway.protocol import rpc_nonce
    assert rpc_nonce({'issued_at_ms':100000,'nonce':'nonce1'},clock=lambda:100000)=='nonce1'
    for p in [{'issued_at_ms':84000,'nonce':'n'},{'issued_at_ms':104000,'nonce':'n'},{'issued_at_ms':100000,'nonce':'!'},{'issued_at_ms':True,'nonce':'n'}]:
        with pytest.raises(ValueError): rpc_nonce(p,clock=lambda:100000)
