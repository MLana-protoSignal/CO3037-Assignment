from pathlib import Path
import json
import pytest
from ai.engine import Engine
from gateway.config import load

@pytest.fixture(scope='module')
def trained():
    cfg=load()['ai']; cfg['dataset_path']='datasets/cropdata_updated.csv'; a=Engine(cfg); result=a.fit(); return a,result

def test_real_dataset_and_evaluation(trained):
    a,r=trained; assert r['ai_status']=='READY' and r['ai_total_samples']==16411 and r['ai_binary_samples']==15289 and r['ai_samples']==15161
    assert r['ai_f1']>=a.cfg['min_f1'] and r['ai_recall']>=a.cfg['min_recall']
    assert len(a.categories['crop ID'])==5

def test_predict_and_reject_unknown(trained):
    a,r=trained; spec=load()['zones'][0]; p,w=a.predict(spec['profile'],{'soil_moisture':25,'temperature':30,'air_humidity':65}); assert 0<=p<=1 and isinstance(w,bool)
    with pytest.raises(ValueError): a.predict({**spec['profile'],'crop ID':'unknown'},{'soil_moisture':25,'temperature':30,'air_humidity':65})
    with pytest.raises(ValueError): a.predict(spec['profile'],{'soil_moisture':25,'temperature':-20,'air_humidity':65})

def test_missing_csv_fails_closed(tmp_path):
    a=Engine({**load()['ai'],'dataset_path':str(tmp_path/'missing.csv')}); a._run(); assert a.status()['ai_status']=='FAILED' and a.model is None

def test_invalid_label_conflict(tmp_path):
    path=tmp_path/'bad.csv'; path.write_text('crop ID,soil_type,Seedling Stage,MOI,temp,humidity,result\nWheat,Soil,Stage,25,30,60,0\nWheat,Soil,Stage,25,30,60,1\n')
    a=Engine({**load()['ai'],'dataset_path':str(path)}); a._run(); assert a.status()['ai_status']=='FAILED'

def test_real_ai_drives_simulated_zone_through_safety(trained):
    from tests.test_gateway import Harness
    h=Harness(); a,r=trained; h.g.ai=a; h.g.ai_update(r)
    h.start('AUTO'); assert h.z.probability>=a.cfg['probability_threshold']; assert h.z.pump
    h.rpc('emergencyStop'); h.flush(); assert h.z.pump is False and h.z.estop
