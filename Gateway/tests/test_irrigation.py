import pytest
from gateway.irrigation import calculate,validate_formula
from gateway.core import Gateway
from gateway.storage import Store
from tests.test_gateway import Harness

FORMULA=dict(area_dm2=25,depth_dm=2,flow_rate_lps=.05,coefficient=.1)
@pytest.mark.parametrize('p,expected',[(0,0),(.5,0),(.5001,0),(.9,40),(1,50)])
def test_formula(p,expected):
    volume,seconds,whole=calculate(p,FORMULA)
    assert whole==expected and volume==pytest.approx(seconds*.05)

@pytest.mark.parametrize('patch',[{'flow_rate_lps':0},{'area_dm2':-1},{'depth_dm':float('nan')},{'coefficient':.3},{'coefficient':True},{'extra':1}])
def test_invalid_formula(patch):
    with pytest.raises(ValueError): validate_formula({**FORMULA,**patch})

def test_split_exact_budget():
    h=Harness(); h.ai.predict=lambda p,d:(.9,True); h.arm(); durations=[]
    for expected in [15,15,10]:
        h.nodes[h.n].soil=25; h.nodes[h.n].telemetry()
        c=[x for x in h.commands if x['action']=='PUMP_ON']; assert len(c)==1
        durations.append(c[0]['duration_sec']); assert durations[-1]==expected
        h.flush(); h.nodes[h.n].telemetry(); assert not h.commands
        h.clock.advance(expected+.01); h.status(); h.nodes[h.n].tick(); h.flush(); assert h.z.pump is False
        h.nodes[h.n].telemetry(); assert not h.commands
        h.clock.advance(11); h.status()
    assert sum(durations)==40 and h.z.remaining==0

def test_cancel_between_pulses():
    h=Harness(); h.start(); assert h.z.remaining>0
    h.clock.advance(15.1); h.status(); h.nodes[h.n].tick(); h.flush()
    h.nodes[h.n].soil=65; h.advance(11); assert h.z.remaining==0 and not h.z.pump

def test_emergency_cancels_plan():
    h=Harness(); h.start(); assert h.z.remaining>0
    h.rpc('emergencyStop'); h.flush(); assert h.z.remaining==0 and h.z.estop and not h.z.pump

def test_formula_rpc_revision_auth_and_persistence(tmp_path):
    h=Harness(str(tmp_path/'g.db')); h.start()
    params={'revision':0,'irrigation_formula':{**FORMULA,'area_dm2':50}}
    assert h.rpc('setIrrigationFormula',params,'unknown')['error']=='invalid_source'
    assert h.z.mode=='AUTO' and h.z.remaining>0
    result=h.rpc('setIrrigationFormula',params,'coreiot'); assert result['ok'] and result['revision']==1
    h.flush(); assert h.z.mode=='OFF' and not h.z.pump and h.z.remaining==0
    assert h.rpc('setIrrigationFormula',params,'local')['error']=='revision_conflict'
    assert h.rpc('getStatus')['irrigation_formula']['area_dm2']==50
    assert h.rpc('setPlantProfile',{**h.z.profile,'revision':1},'local')['ok']; h.flush()
    g=Gateway(h.cfg,Store(str(tmp_path/'g.db')),h.ai,lambda _:True,['local'],h.clock)
    assert g.zones[h.n].formula['area_dm2']==50 and g.zones[h.n].rev==2 and g.zones[h.n].remaining==0

def test_quota_between_pulses():
    h=Harness(); h.z.spec['max_pump_sec_per_hour']=30; h.store.reserve(h.n,15,30); h.start()
    h.clock.advance(15.1); h.status(); h.nodes[h.n].tick(); h.flush(); h.advance(11)
    assert not h.z.pump and h.z.remaining==0

def test_boundary_no_pump():
    h=Harness(); h.ai.predict=lambda p,d:(.5,True); h.arm(); h.nodes[h.n].telemetry(); assert not h.commands and h.z.remaining==0

def test_v10_config_row_migrates(tmp_path):
    h=Harness(str(tmp_path/'old.db'))
    h.store.save_config(h.n,7,h.z.profile)  # v1.0 format, no formula key
    g=Gateway(h.cfg,Store(str(tmp_path/'old.db')),h.ai,lambda _:True,['local'],h.clock)
    assert g.zones[h.n].rev==7 and g.zones[h.n].formula==FORMULA
    assert g.zones[h.n].mode=='OFF' and g.zones[h.n].remaining==0

def test_local_formula_invalid_and_valid():
    # Explicit fixture below uses the normal local RPC path, not just direct math.
    h=Harness()
    p={'revision':0,'irrigation_formula':{**FORMULA,'flow_rate_lps':0}}
    with pytest.raises(ValueError): h.rpc('setIrrigationFormula',p)
    assert h.z.rev==0 and h.z.formula==FORMULA
    p['irrigation_formula']={**FORMULA,'coefficient':.05}
    assert h.rpc('setIrrigationFormula',p)['ok']; h.flush(); assert h.z.formula['coefficient']==.05

def test_plan_needs_fresh_sample_after_cooldown():
    h=Harness(); h.start(); h.clock.advance(15.1); h.status(); h.nodes[h.n].tick(); h.flush()
    assert not h.z.pump and h.z.remaining>0
    h.advance(11,telemetry=False); assert not h.z.pump and not h.commands
    h.nodes[h.n].telemetry(); assert any(c['action']=='PUMP_ON' for c in h.commands)

def test_invalid_ai_probability_disarms():
    h=Harness(); h.arm(); h.ai.predict=lambda p,d:(float('nan'),True)
    h.nodes[h.n].telemetry(); assert h.z.mode=='OFF' and h.z.remaining==0 and h.z.fault=='ai_or_input_invalid'
