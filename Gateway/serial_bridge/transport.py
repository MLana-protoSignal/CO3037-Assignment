"""Host-side bridge owns one volatile session; no command persists to disk."""
import queue, time, threading
from gateway.mqtt import Broker
from gateway.protocol import new_id, now_ms, valid_command, frame, loads
class HostTransport:
    def __init__(self,simulation=False):
        self.simulation=simulation; self.lock=threading.RLock(); self.session=None; self.last_status=0; self.commands=queue.Queue(maxsize=128); self.seen={}; self.device_ready=False
        self.broker=Broker('bridge',self._message,self._connection)
    def _connection(self,online):
        with self.lock:
            self.session=new_id() if online and self.device_ready else None
            self.last_status=0; self.seen.clear()
    def attach(self,ready):
        with self.lock:
            if not ready and self.session:
                self.broker.publish('iot/bridge/status',{'session':self.session,'online':False,'ts':now_ms(),'simulation':self.simulation},retain=True)
            self.device_ready=ready; self.session=new_id() if ready and self.broker.connected.is_set() else None; self.last_status=0; self.seen.clear()
    def _message(self,topic,c):
        with self.lock:
            if not self.session: return
            try: valid_command(c,self.session)
            except (ValueError,KeyError,TypeError): return
            if c['command_id'] in self.seen: return
            try: self.commands.put_nowait(c)
            except queue.Full: return
            self.seen[c['command_id']]=c['expires_at_ms']
    def next_command(self):
        with self.lock:
            while True:
                try: c=self.commands.get_nowait()
                except queue.Empty: return None
                try: valid_command(c,self.session); return c
                except (ValueError,KeyError,TypeError): continue
    def status(self):
        with self.lock:
            if self.session and time.monotonic()-self.last_status>=2:
                self.broker.publish('iot/bridge/status',{'session':self.session,'online':True,'ts':now_ms(),'simulation':self.simulation},retain=True)
                self.last_status=time.monotonic()
                self.seen={k:v for k,v in self.seen.items() if v>=now_ms()}
    def publish(self,data):
        with self.lock:
            if not self.session: return False
            self.status()
            return self.broker.publish('iot/bridge/frame',{'session':self.session,'ts':now_ms(),'frame':data})
    def start(self): self.broker.start()
    def close(self): self.attach(False); self.broker.stop()
