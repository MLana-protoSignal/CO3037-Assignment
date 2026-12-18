import os, re
from pathlib import Path
import yaml
from gateway.protocol import ident, strict_int, number, boolean, station_mac, MAX_ESPNOW_PUMP_SECONDS
from ai.engine import CAT
from gateway.irrigation import validate_formula

def load(path=None):
    c=yaml.safe_load(Path(path or os.getenv('GATEWAY_CONFIG','config/gateway.yaml')).read_text(encoding='utf-8'))
    boolean(c['simulation_only'])
    for k in ('bridge_timeout_sec','max_frame_age_sec','ack_timeout_sec','read_timeout_sec','read_min_interval_sec','cloud_interval_sec'): strict_int(c[k],1,86400)
    strict_int(c['command_ttl_ms'],100,10000)
    a=c['ai']; strict_int(a['irrigation_label'],0,1); strict_int(a['cv_folds'],2,10); strict_int(a['n_jobs'],1,32)
    for k in ('probability_threshold','min_f1','min_recall'): number(a[k],0,1)
    if a['probability_threshold'] != 0.5 or a['irrigation_label'] != 1: raise ValueError('DOCX formula requires P(y=1) and threshold 0.5')
    strict_int(c['storage']['retention_days'],1,3650); strict_int(c['storage']['outbox_limit_per_destination'],100,1000000)
    if not c['zones']: raise ValueError('at least one zone required')
    ids=set(); envs=set(); macs=set()
    for z in c['zones']:
        n=ident(z['node_id']); ident(z['zone_id']); key=token_key('',n)
        if n in ids or key in envs: raise ValueError('duplicate node or token env collision')
        ids.add(n); envs.add(key); boolean(z['commissioned'])
        if set(z['profile'])!=set(CAT) or not all(isinstance(v,str) and v for v in z['profile'].values()): raise ValueError('invalid profile')
        for k in ('sensor_interval_sec','offline_timeout_sec','sensor_stale_sec','min_rest_sec','soak_time_sec','max_pump_sec_per_hour'): strict_int(z[k],2,3600)
        strict_int(z['max_pump_duration_sec'],1,120)
        if 'max_timed_pump_duration_sec' in z:
            strict_int(z['max_timed_pump_duration_sec'],1,MAX_ESPNOW_PUMP_SECONDS if z.get('espnow_mac') else 120)
        if 'max_timed_pump_sec_per_hour' in z:
            strict_int(z['max_timed_pump_sec_per_hour'],2,3600)
        z['irrigation_formula']=validate_formula(z['irrigation_formula'])
        if not 0 < z['target_soil_moisture'] < z['hard_wet_limit'] <=100: raise ValueError('invalid moisture limits')
        if z['sensor_interval_sec']>=min(z['offline_timeout_sec'],z['sensor_stale_sec']): raise ValueError('sensor interval must be below stale and offline timeouts')
        if z.get('espnow_mac') is not None:
            mac = station_mac(z['espnow_mac'])
            if mac in macs: raise ValueError('duplicate ESP-NOW MAC')
            if c['simulation_only'] or z['sensor_interval_sec'] != 10:
                raise ValueError('ESP-NOW zones require physical mode and a 10-second sampling interval')
            macs.add(mac)
            z['espnow_mac'] = mac
    if 'espnow_auto_zone_template' in c:
        template = next((z for z in c['zones'] if z['node_id'] == c['espnow_auto_zone_template']), None)
        if c['simulation_only'] or not template or template['sensor_interval_sec'] != 10:
            raise ValueError('Automatic ESP-NOW zones require a physical 10-second zone template')
        if any(n.startswith('esp32_') for n in ids):
            raise ValueError('The esp32_ node ID prefix is reserved for automatic ESP-NOW zones')
    for name,p in c['platforms'].items():
        boolean(p['enabled']); boolean(p['tls']); strict_int(p['port'],1,65535)
        auth=p.get('auth_type','access_token')
        if auth not in ('access_token','mqtt_basic'): raise ValueError('unsupported platform auth_type')
        if name=='coreiot' and auth!='mqtt_basic': raise ValueError('CoreIoT requires mqtt_basic authentication')
        if 'espnow_device_profile' in p:
            profile = p['espnow_device_profile']
            if profile is not None and (not isinstance(profile,str) or len(profile)>255
                                        or (profile and not profile.isprintable())):
                raise ValueError('ESP-NOW device profile must be a printable name of up to 255 characters')
            p['espnow_device_profile'] = profile.strip() if profile else ''
        if 'espnow_gateway_enabled' in p:
            if name != 'coreiot': raise ValueError('espnow_gateway_enabled is only used by CoreIoT')
            boolean(p['espnow_gateway_enabled'])
        # CoreIoT may explicitly use MQTT Basic over plain TCP (port 1883).
        # Other remote platforms retain the original TLS requirement.
        if name not in ('local', 'coreiot') and p['enabled'] and not p['tls']:
            raise ValueError('cloud TLS required (CoreIoT exception only)')
    return c

def token_key(prefix,node): return prefix+'_TOKEN_'+re.sub('[^A-Z0-9_]','_',node.upper())

def basic_key(prefix,field,node):
    """Environment variable for MQTT Basic device credentials."""
    return prefix+'_'+field+'_'+re.sub('[^A-Z0-9_]','_',node.upper())
