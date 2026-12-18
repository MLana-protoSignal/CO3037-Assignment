"""Optional Windows end-to-end check, safe only when zone is OFF.
Reads status, then requests a real sample ONLY if operator explicitly opts in.
"""
import argparse, getpass, uuid, time
from urllib.parse import urlparse
from provision_platform import Api

def main():
    p=argparse.ArgumentParser(); p.add_argument('--url',default='http://localhost:8080'); p.add_argument('--node',default='node_01'); p.add_argument('--read',action='store_true'); a=p.parse_args(); u=urlparse(a.url)
    if u.scheme!='https' and not (u.scheme=='http' and u.hostname in ('localhost','127.0.0.1')): raise SystemExit('HTTPS required for non-local endpoint')
    api=Api(a.url,input('Tenant admin email: '),getpass.getpass('Tenant admin password: ')); device=api.request('GET','/api/tenant/devices',params={'deviceName':'Irrigation '+a.node}); path='/api/rpc/twoway/'+device['id']['id']
    def rpc(method): return api.request('POST',path,json={'method':method,'params':{'issued_at_ms':time.time_ns()//1000000,'nonce':uuid.uuid4().hex},'timeout':15000,'persistent':False})
    status=rpc('getStatus'); print('Status:',status)
    if a.read:
        if status.get('mode')!='OFF': raise SystemExit('Refusing to trigger read while automation could run. Set OFF first.')
        result=rpc('readSensors'); print('Read:',result)
        if not result.get('ok') or not result.get('request_id'): raise SystemExit('Read test failed')
if __name__=='__main__': main()
