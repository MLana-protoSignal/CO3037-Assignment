"""Simulates independent node timers, ACK, read-on-demand and sensor drift."""
import argparse, logging, random, time
from gateway.config import load
from gateway.protocol import DEFAULT_ESPNOW_INTERVAL_MIN, new_id


class DiscoverySimulation:
    candidates = {'02:00:00:00:00:01': -39, '02:00:00:00:00:02': -58}

    def __init__(self, send):
        self.send = send
        self.boot = new_id()
        self.seq = 0
        self.paired = set()
        self.next_sample = {}
        self.intervals = {}

    def command(self, request):
        header = {'version': 1, 'command_id': request['command_id']}
        if request['action'] == 'SCAN_ESPNOW':
            self.send({**header, 'type': 'espnow_scan', 'ok': True,
                       'peers': [{'mac': mac, 'rssi': rssi} for mac, rssi in self.candidates.items()]})
        elif request['action'] == 'PAIR_ESPNOW':
            mac = request['mac']
            result = {**header, 'type': 'espnow_pair', 'mac': mac}
            if mac in self.candidates:
                self.paired.add(mac)
                self.send({**result, 'ok': True})
                self.next_sample[mac] = 0
            else:
                self.send({**result, 'ok': False, 'error': 'peer_timeout'})
        elif request['action'] == 'UNPAIR_ESPNOW':
            mac = request['mac']
            self.paired.discard(mac)
            self.intervals.pop(mac, None)
            self.next_sample.pop(mac, None)
            self.send({**header, 'type': 'espnow_unpair', 'mac': mac, 'ok': True})
        elif request['action'] == 'SET_POLL':
            mac = request['mac']
            result = {**header, 'type': 'espnow_poll', 'mac': mac}
            if mac not in self.paired:
                self.send({**result, 'ok': False, 'error': 'espnow_pair_required'})
                return
            self.intervals[mac] = request['interval_min']
            self.next_sample[mac] = 0
            self.send({**result, 'ok': True})

    def tick(self):
        now = time.monotonic()
        for mac in sorted(self.paired):
            if now < self.next_sample[mac]:
                continue
            self.next_sample[mac] = now + self.intervals.get(mac, DEFAULT_ESPNOW_INTERVAL_MIN) * 60
            self.seq += 1
            self.send({'version': 1, 'type': 'espnow_sample', 'mac': mac, 'boot_id': self.boot,
                       'seq': self.seq, 'soil_moisture': round(random.uniform(25, 35), 2)})


class Node:
    def __init__(self,n,interval,send,clock=time.monotonic):
        self.clock=clock; self.n,self.interval,self.send=n,interval,send; self.boot=new_id(); self.seq=0; self.pump=False; self.until=0; self.next_sample=0; self.soil=25.; self.last_tick=self.clock(); self.seen={}
    def emit(self,t,**kwargs):
        self.seq+=1; self.send(dict(version=1,type=t,node_id=self.n,boot_id=self.boot,seq=self.seq,**kwargs))
    def telemetry(self,request=None):
        d={'temperature':30.0,'air_humidity':65.0,'soil_moisture':round(self.soil,2),'pump_state':self.pump}
        self.emit('telemetry',data=d,**({'request_id':request,'source':'on_demand'} if request else {}))
    def command(self,c,drop_ack=False):
        k=c['command_id']; a=c['action']; now=self.clock()
        if k in self.seen: return
        self.seen[k]=now; self.seen={k:v for k,v in self.seen.items() if now-v<120}
        if a=='READ_SENSORS': self.telemetry(k); return
        if a=='SET_INTERVAL':
            self.interval=c['interval_sec']; self.next_sample=now+self.interval
            if not drop_ack: self.emit('ack',command_id=k,success=True,pump_state=self.pump)
            return
        old=self.pump; success=True
        if a=='PUMP_ON':
            if self.pump: success=False
            else: self.pump=True; self.until=now+min(c['duration_sec'],120)
        elif a=='PUMP_OFF': self.pump=False; self.until=0
        if not drop_ack: self.emit('ack',command_id=k,success=success,pump_state=self.pump)
        if old!=self.pump: self.emit('event',pump_state=self.pump,event='pump_changed')
    def tick(self):
        now=self.clock(); dt=now-self.last_tick; self.last_tick=now
        self.soil=max(1,min(100,self.soil+dt*(.5 if self.pump else -.01)))
        if self.pump and now>=self.until:
            self.pump=False; self.emit('event',pump_state=False,event='timer_expired')
        if now>=self.next_sample: self.telemetry(); self.next_sample=now+self.interval

def main():
    from serial_bridge.transport import HostTransport
    p=argparse.ArgumentParser(); p.add_argument('--config',default='config/demo.yaml'); p.add_argument('--drop-ack',action='store_true'); p.add_argument('--offline-node'); p.add_argument('--offline-after',type=int,default=30); a=p.parse_args()
    logging.basicConfig(level=logging.INFO); config=load(a.config); t=HostTransport(simulation=True); nodes={s['node_id']:Node(s['node_id'],s['sensor_interval_sec'],lambda data: t.publish(data) if available(data['node_id']) else False) for s in config['zones']}; t.start(); t.attach(True); start=time.monotonic()
    discovery = DiscoverySimulation(t.publish)
    def available(n): return n!=a.offline_node or time.monotonic()-start<a.offline_after
    try:
        while True:
            t.status(); c=t.next_command()
            if c and c['action'] in ('SCAN_ESPNOW', 'PAIR_ESPNOW', 'UNPAIR_ESPNOW', 'SET_POLL'):
                discovery.command(c)
            elif c and c['target'] in nodes and available(c['target']):
                nodes[c['target']].command(c,a.drop_ack)
            discovery.tick()
            for n,x in nodes.items():
                x.tick()
            time.sleep(.05)
    except KeyboardInterrupt: pass
    finally: t.close()
if __name__=='__main__': main()
