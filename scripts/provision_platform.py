"""Create/reuse zone devices, record tokens, register widget, generate dashboard.
Uses the target platform's documented REST API. Never prints access tokens.
"""
import argparse, getpass, json, os, sys, uuid
from pathlib import Path
from urllib.parse import urlparse
import requests
from dotenv import dotenv_values
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT))
from gateway.config import load, token_key

def uid(): return str(uuid.uuid4())

DISCOVERY_TITLE = 'Thiết bị ESP-NOW'
DISCOVERY_FQN = 'espnow_discovery_v1'
DISCOVERY_DEVICE = 'ESP-NOW Local Gateway'
IRRIGATION_FQN = 'irrigation_control_v11_hotfix2'


def discovery_widget_type():
    assets = ROOT/'thingsboard'
    config = {'title': DISCOVERY_TITLE, 'showTitle': False, 'settings': {},
              'targetDevice': {'type': 'entity'}, 'datasources': [], 'actions': {}, 'padding': '0px'}
    return {'fqn': DISCOVERY_FQN, 'name': DISCOVERY_TITLE, 'description': 'Discover and pair ESP-NOW nodes',
            'deprecated': False, 'descriptor': {
                'type': 'rpc', 'sizeX': 12, 'sizeY': 12, 'resources': [],
                'templateHtml': (assets/'discovery.html').read_text(encoding='utf-8'),
                'templateCss': (assets/'widget.css').read_text(encoding='utf-8'),
                'controllerScript': (assets/'discovery.js').read_text(encoding='utf-8'),
                'settingsForm': [], 'dataKeySettingsForm': [],
                'defaultConfig': json.dumps(config)}}


def add_discovery_widget(dashboard_data, device_id, widget_fqn):
    config = dashboard_data['configuration']
    widgets = config['widgets']
    aliases = config['entityAliases']
    states = config['states']
    state = next((v for v in states.values() if v.get('root')), next(iter(states.values())))
    layout = state['layouts']['main']
    placements = layout['widgets']
    alias = next((a for a in aliases if aliases[a].get('alias') == DISCOVERY_DEVICE), None) or uid()
    aliases[alias] = {'id': alias, 'alias': DISCOVERY_DEVICE,
                      'filter': {'type': 'singleEntity',
                                 'singleEntity': {'entityType': 'DEVICE', 'id': device_id}}}
    existing = next((wid for wid in placements if widgets[wid].get('typeFullFqn') == widget_fqn), None)
    wid = existing or uid()
    if not existing:
        row = max((v['row'] + v['sizeY'] for v in placements.values()), default=0)
        placements[wid] = {'sizeX': layout.get('gridSettings', {}).get('columns', 24),
                           'sizeY': 12, 'row': row, 'col': 0}
    widgets[wid] = {'id': wid, 'typeFullFqn': widget_fqn, 'type': 'rpc', **placements[wid],
                    'config': {'title': DISCOVERY_TITLE, 'showTitle': False, 'padding': '0px',
                               'targetDevice': {'type': 'entity', 'entityAliasId': alias},
                               'datasources': [], 'settings': {}, 'actions': {}}}


def remove_legacy_irrigation_panels(dashboard_data):
    config = dashboard_data['configuration']
    widgets = config['widgets']
    zone_names = {'node_01', 'node_02', 'Irrigation node_01', 'Irrigation node_02'}
    removed = set()
    for wid, widget in widgets.items():
        if widget.get('typeFullFqn') not in (IRRIGATION_FQN, 'tenant.' + IRRIGATION_FQN):
            continue
        settings = widget.get('config', {})
        target = settings.get('targetDevice', {})
        alias = config['entityAliases'].get(target.get('entityAliasId'), {})
        if zone_names.intersection((settings.get('settings', {}).get('nodeName'), alias.get('alias'))):
            removed.add(wid)
    for wid in removed:
        del widgets[wid]
    for state in config['states'].values():
        for layout in state.get('layouts', {}).values():
            for wid in removed:
                layout.get('widgets', {}).pop(wid, None)
    return len(removed)


def save_tokens(file, tokens):
    tmp = file.with_suffix('.tmp')
    tmp.write_text(''.join(f'{k}="{v}"\n' for k,v in tokens.items() if v is not None), encoding='utf-8')
    if os.name != 'nt':
        tmp.chmod(0o600)
    tmp.replace(file)


def provision_discovery(api, file, tokens, dashboard_id, devices_only, *, replace_irrigation_panels=False):
    device = api.request('GET', '/api/tenant/devices', allow404=True,
                         params={'deviceName': DISCOVERY_DEVICE})
    if not device:
        device = {'name': DISCOVERY_DEVICE}
    info = device.get('additionalInfo') or {}
    if info.get('gateway') is not True:
        device['additionalInfo'] = {**info, 'gateway': True}
        device = api.request('POST', '/api/device', json=device)
    device_id = device['id']['id']
    credentials = api.request('GET', f'/api/device/{device_id}/credentials')
    token = credentials.get('credentialsId')
    if credentials['credentialsType'] != 'ACCESS_TOKEN' or not token or any(c in token for c in '\r\n"\\$'):
        raise RuntimeError('ESP-NOW Local Gateway requires a valid access token')
    tokens['LOCAL_ESPNOW_GATEWAY_TOKEN'] = token
    save_tokens(file, tokens)
    print('Gateway ready:', DISCOVERY_DEVICE)
    if devices_only:
        return
    wt = api.request('POST', '/api/widgetType', params={'updateExistingByFqn': 'true'},
                     json=discovery_widget_type())
    fqn = wt.get('fqn', DISCOVERY_FQN)
    fqn = fqn if fqn.startswith('tenant.') else 'tenant.' + fqn
    if dashboard_id:
        data = api.request('GET', f'/api/dashboard/{dashboard_id}')
    else:
        data = dashboard({}, True)
        data['title'] = DISCOVERY_TITLE
        data['configuration']['description'] = 'ESP-NOW discovery and sensor telemetry'
    if replace_irrigation_panels:
        removed = remove_legacy_irrigation_panels(data)
    add_discovery_widget(data, device_id, fqn)
    result = api.request('POST', '/api/dashboard', json=data)
    if replace_irrigation_panels:
        print('Legacy irrigation panels removed:', removed)
    print('Dashboard:', api.url + '/dashboards/' + result['id']['id'])


def widget_type():
    p=ROOT/'thingsboard'
    config={'title':'Smart Irrigation','showTitle':False,'settings':{'nodeName':'Zone','localAdmin':False},'targetDevice':{'type':'entity'},'datasources':[],'actions':{},'padding':'0px','enableFullscreen':True}
    return {'fqn':IRRIGATION_FQN,'name':'Smart Irrigation Control (Hotfix 2)','description':'On-demand sensor reads, AI, pump and zone profile management','deprecated':False,'descriptor':{'type':'rpc','sizeX':12,'sizeY':12,'resources':[],'templateHtml':(p/'widget.html').read_text(encoding='utf-8'),'templateCss':(p/'widget.css').read_text(encoding='utf-8'),'controllerScript':(p/'widget.js').read_text(encoding='utf-8'),'settingsForm':[{'id':'nodeName','name':'Node name','type':'text','default':'Zone'},{'id':'localAdmin','name':'Local admin controls','type':'switch','default':False}], 'dataKeySettingsForm':[],'defaultConfig':json.dumps(config)}}

def dashboard(devices,local,widget_fqn='tenant.'+IRRIGATION_FQN):
    # Native charts require version-specific configuration. Add them in the UI.
    aliases={}; widgets={}; layouts={}
    for i,(n,device) in enumerate(devices.items()):
        alias=uid(); aliases[alias]={'id':alias,'alias':n,'filter':{'type':'singleEntity','singleEntity':{'entityType':'DEVICE','id':device}}}
        wid=uid()
        widgets[wid]={'id':wid,'typeFullFqn':widget_fqn,'type':'rpc','sizeX':24,'sizeY':18,'row':i*18,'col':0,'config':{'title':n,'showTitle':False,'enableFullscreen':True,'padding':'0px','targetDevice':{'type':'entity','entityAliasId':alias},'datasources':[],'settings':{'nodeName':n,'localAdmin':local},'actions':{}}}
        layouts[wid]={k:widgets[wid][k] for k in ['sizeX','sizeY','row','col']}
    return {'title':'Intelligent Local IoT Gateway (Widget Hotfix 2)','configuration':{'description':'Irrigation multi-zone dashboard; native charts added via UI','widgets':widgets,'entityAliases':aliases,'filters':{},'states':{'default':{'name':'Irrigation','root':True,'layouts':{'main':{'widgets':layouts,'gridSettings':{'columns':24,'margin':8,'backgroundColor':'#f3f5f3'}}}}},'settings':{'stateControllerId':'entity','showTitle':True,'showDashboardsSelect':True,'showEntitiesSelect':True},'timewindow':{'realtime':{'timewindowMs':3600000},'aggregation':{'type':'NONE','limit':1000}}}}

class Api:
    def __init__(self,url,email,password):
        self.url=url.rstrip('/'); self.s=requests.Session()
        r=self.s.post(self.url+'/api/auth/login',json={'username':email,'password':password},timeout=25,allow_redirects=False); r.raise_for_status()
        self.s.headers['X-Authorization']='Bearer '+r.json()['token']
    def request(self,method,path,allow404=False,**kw):
        r=self.s.request(method,self.url+path,timeout=25,allow_redirects=False,**kw)
        if allow404 and r.status_code==404: return None
        if not 200<=r.status_code<300: raise RuntimeError(f'{method} {path}: HTTP {r.status_code}; check permissions and platform version')
        return r.json() if r.content else None

def main():
    p=argparse.ArgumentParser(); p.add_argument('--target',choices=['local','coreiot','thingsboard_cloud'],required=True); p.add_argument('--url'); p.add_argument('--config',default=str(ROOT/'config/gateway.yaml')); p.add_argument('--devices-only',action='store_true'); p.add_argument('--dashboard-id')
    p.add_argument('--espnow-discovery', action='store_true', help='Set up the ThingsBoard Local Gateway Device and discovery widget')
    p.add_argument('--irrigation-widget-only', action='store_true', help='Update the Smart Irrigation widget type')
    p.add_argument('--discovery-widget-only', action='store_true', help='Update the ESP-NOW widget type')
    p.add_argument('--replace-irrigation-panels', action='store_true',
                   help='Replace the node_01 and node_02 Smart Irrigation panels on the selected dashboard')
    a=p.parse_args()
    if (a.espnow_discovery or a.discovery_widget_only) and a.target != 'local':
        p.error('ESP-NOW discovery requires --target local')
    if a.replace_irrigation_panels and (not a.espnow_discovery or not a.dashboard_id or
                                       a.devices_only or a.discovery_widget_only or a.irrigation_widget_only):
        p.error('--replace-irrigation-panels requires --espnow-discovery and --dashboard-id')
    dashboard_id = str(uuid.UUID(a.dashboard_id)) if a.dashboard_id else None
    url=a.url or ('http://localhost:8080' if a.target=='local' else '')
    u=urlparse(url)
    if not u.hostname or u.username or u.password or u.query or u.fragment or u.scheme not in ('http','https') or (u.scheme!='https' and not (a.target=='local' and u.hostname in ('localhost','127.0.0.1'))): raise SystemExit('Use HTTPS except localhost for local setup; do not embed credentials')
    file=ROOT/'secrets/platform-tokens.env'
    if not file.exists(): raise SystemExit('Run setup first')
    cfg=load(a.config); platform=cfg['platforms'][a.target]; tokens=dotenv_values(file); devices={}; api=Api(url,input('Tenant admin email: '),getpass.getpass('Tenant admin password: '))
    if a.irrigation_widget_only or a.discovery_widget_only:
        if a.irrigation_widget_only:
            api.request('POST', '/api/widgetType', params={'updateExistingByFqn': 'true'}, json=widget_type())
            print('Smart Irrigation widget updated')
        if a.discovery_widget_only:
            api.request('POST', '/api/widgetType', params={'updateExistingByFqn': 'true'}, json=discovery_widget_type())
            print('ESP-NOW discovery widget updated')
        return
    if a.espnow_discovery:
        provision_discovery(api, file, tokens, dashboard_id, a.devices_only,
                            replace_irrigation_panels=a.replace_irrigation_panels)
        return
    for z in cfg['zones']:
        n=z['node_id']; name='Irrigation '+n; device=api.request('GET','/api/tenant/devices',allow404=True,params={'deviceName':name})
        if not device: device=api.request('POST','/api/device',json={'name':name,'type':'Irrigation'})
        id=device['id']['id']; credentials=api.request('GET',f'/api/device/{id}/credentials')
        if platform.get('auth_type', 'access_token') == 'mqtt_basic':
            if credentials['credentialsType'] != 'MQTT_BASIC':
                raise RuntimeError(f'{name}: set MQTT Basic device credentials in CoreIoT UI first; '
                                   'the provisioning script never overwrites device credentials')
            # Device MQTT Basic username/password are configured separately in UI and secrets.
            # Transport may use plain TCP for CoreIoT; REST provisioning remains HTTPS-only.
        else:
            if credentials['credentialsType'] != 'ACCESS_TOKEN':
                raise RuntimeError(f'{name} must use ACCESS_TOKEN')
            token = credentials['credentialsId']
            if not token or any(c in token for c in '\r\n"\\$'):
                raise RuntimeError('Unsupported token characters; create normal access token')
            tokens[token_key(platform['token_prefix'], n)] = token
        devices[n] = id
        print('Device ready:', name)
    save_tokens(file,tokens)
    if a.devices_only: return
    # Some older CoreIoT builds use a different widget schema; retain manual editor fallback.
    try:
        wt=api.request('POST','/api/widgetType',params={'updateExistingByFqn':'true'},json=widget_type())
        fqn=wt.get('fqn',IRRIGATION_FQN); fqn=fqn if fqn.startswith('tenant.') else 'tenant.'+fqn
        d=dashboard(devices,a.target=='local',fqn)
        if dashboard_id: d['id']={'entityType':'DASHBOARD','id':dashboard_id}
        result=api.request('POST','/api/dashboard',json=d); print('Dashboard:',url.rstrip('/')+'/dashboards/'+result['id']['id'])
    except Exception as e:
        print('Devices/tokens saved. Dashboard auto-provision not completed:',type(e).__name__,str(e)); print('Use docs/DASHBOARD.md and thingsboard/widget.* to create dashboard manually.'); raise SystemExit(2)
if __name__=='__main__': main()
