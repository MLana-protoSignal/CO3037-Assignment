import json, math, re, time, uuid
MAX_FRAME = 4096
MAX_ESPNOW_PUMP_SECONDS = 2**32 - 1
DEFAULT_ESPNOW_INTERVAL_MIN = 30
MAX_ESPNOW_INTERVAL_MIN = 1440
ID = re.compile(r'^[A-Za-z0-9_-]{1,80}$')
MAC = re.compile(r'(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}')

def station_mac(value):
    if not isinstance(value, str) or not MAC.fullmatch(value):
        raise ValueError('invalid MAC address')
    if int(value[:2], 16) & 1 or value == '00:00:00:00:00:00':
        raise ValueError('invalid station MAC address')
    return value.upper()

def now_ms(): return time.time_ns()//1_000_000
def new_id(): return uuid.uuid4().hex
def ident(v):
    if not isinstance(v,str) or not ID.fullmatch(v): raise ValueError('invalid identifier')
    return v
def strict_int(v, lo, hi):
    if type(v) is not int or not lo <= v <= hi: raise ValueError('invalid integer')
    return v
def number(v, lo, hi):
    if type(v) not in (float,int) or not math.isfinite(v) or not lo <= v <= hi: raise ValueError('sensor out of range')
    return float(v)
def boolean(v):
    if type(v) is not bool: raise ValueError('expected boolean')
    return v
def dumps(obj): return json.dumps(obj,ensure_ascii=True,allow_nan=False,separators=(',',':'))
def loads(raw):
    if len(raw)>MAX_FRAME: raise ValueError('frame too large')
    def pairs(items):
        d={}
        for k,v in items:
            if k in d: raise ValueError('duplicate key')
            d[k]=v
        return d
    x=json.loads(raw,object_pairs_hook=pairs,parse_constant=lambda _: (_ for _ in ()).throw(ValueError('nonfinite')))
    if not isinstance(x,dict): raise ValueError('object required')
    return x

def frame(x):
    if type(x.get('version')) is not int or x['version']!=1: raise ValueError('protocol version')
    t=x.get('type'); ident(x['node_id']); ident(x['boot_id']); strict_int(x['seq'],0,2**53-1)
    if t=='telemetry':
        d=x['data']; x['data']={'temperature':number(d['temperature'],-40,85),'air_humidity':number(d['air_humidity'],0,100),'soil_moisture':number(d['soil_moisture'],0,100),'pump_state':boolean(d['pump_state'])}
        if 'request_id' in x: ident(x['request_id'])
        if x.get('source')=='on_demand' and 'request_id' not in x: raise ValueError('missing request_id for on-demand sample')
    elif t in ('heartbeat','event','ack'):
        boolean(x['pump_state'])
        if t=='ack':
            ident(x['command_id']); boolean(x['success'])
    elif t=='error':
        if not isinstance(x.get('message'),str): raise ValueError('error message')
    else: raise ValueError('unknown frame type')
    return x

def command(node, action, session, ttl_ms=4000, **params):
    return dict(version=1,type='command',command_id=new_id(),target=ident(node),action=action,session=ident(session),expires_at_ms=now_ms()+ttl_ms,**params)

def valid_command(x, session):
    if x.get('version')!=1 or x.get('type')!='command' or x.get('session')!=session: raise ValueError('wrong command session')
    ident(x['target']); ident(x['command_id']); strict_int(x['expires_at_ms'],now_ms(),now_ms()+30000)
    a=x['action']
    if 'mac' in x: station_mac(x['mac'])
    if a=='PUMP_ON': strict_int(x['duration_sec'],1,MAX_ESPNOW_PUMP_SECONDS if 'mac' in x else 120)
    elif a=='SET_INTERVAL': strict_int(x['interval_sec'],2,3600)
    elif a=='SET_POLL':
        station_mac(x['mac'])
        strict_int(x['interval_min'],1,MAX_ESPNOW_INTERVAL_MIN)
    elif a in ('SCAN_ESPNOW', 'PAIR_ESPNOW', 'UNPAIR_ESPNOW'):
        if x['target'] != 'espnow_master': raise ValueError('invalid discovery target')
        if a != 'SCAN_ESPNOW': station_mac(x['mac'])
    elif a not in ('PUMP_OFF','READ_SENSORS'): raise ValueError('unknown action')
    return x

def rpc_nonce(params, clock=now_ms):
    stamp=params.get('issued_at_ms'); nonce=ident(params.get('nonce'))
    if type(stamp) is not int or not -3000<=clock()-stamp<=15000: raise ValueError('rpc expired or client clock invalid')
    return nonce

def pump_seconds(params):
    if isinstance(params, dict):
        params = params.get('pump_time', params.get('seconds'))
    if type(params) is float and params.is_integer():
        params = int(params)
    if type(params) is not int or params < 0:
        raise ValueError('pump_time must be a nonnegative whole number of seconds')
    return params

def is_safety_rpc(method, params):
    return (method in ('emergencyStop', 'pumpOff')
            or (method == 'setMode' and params.get('mode') == 'OFF')
            or (method == 'setPumpTime' and type(params.get('pump_time')) is int and params['pump_time'] == 0))
