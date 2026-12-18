import logging, os, queue, signal, threading, time
from pathlib import Path
from gateway.config import load
from gateway.core import Gateway
from gateway.storage import Store
from gateway.mqtt import Broker
from gateway.platform import Platforms
from gateway.discovery import Discovery
from gateway.reports import EmailReports
from ai.engine import Engine

def main():
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(name)s %(message)s')
    log=logging.getLogger('gateway'); cfg=load(); storage=cfg['storage']; Path(storage['path']).parent.mkdir(parents=True,exist_ok=True)
    store=Store(storage['path'],storage['outbox_limit_per_destination'],storage['retention_days'])
    done=threading.Event(); messages=queue.Queue(maxsize=2048); overload=threading.Event()
    def enqueue(t,m):
        try: messages.put_nowait((t,m))
        except queue.Full: overload.set()
    broker=Broker('gateway',enqueue,lambda online: enqueue('link',online)); ai=Engine(cfg['ai'])
    core=Gateway(cfg,store,ai,lambda c:broker.publish('iot/bridge/command',c),[k for k,v in cfg['platforms'].items() if v['enabled']]); ai.callback=core.ai_update
    discovery = Discovery(core, store)
    core.reports = EmailReports(store)
    platforms=Platforms(cfg,store,core,discovery)
    for s in (signal.SIGINT,signal.SIGTERM): signal.signal(s,lambda *_:done.set())
    core.initialize(); broker.start(); platforms.start(); ai.start(); last_prune=0; last_tick=0; last_report_tick=0
    try:
        while not done.is_set():
            if overload.is_set():
                with core.lock: core._reset_link('queue_overload')
                overload.clear()
                while not messages.empty():
                    try: messages.get_nowait()
                    except queue.Empty: break
            try:
                t,m=messages.get(timeout=.2)
                if t=='iot/bridge/status': core.bridge_status(m)
                elif t=='iot/bridge/frame':
                    data = m['frame']
                    if isinstance(data, dict) and data.get('type') in ('espnow_scan', 'espnow_pair', 'espnow_sample', 'espnow_ack', 'espnow_poll', 'espnow_unpair'):
                        discovery.receive(m)
                    else:
                        core.receive(m)
                elif t=='link' and not m:
                    with core.lock:
                        if core.session: core._reset_link('mqtt_disconnected')
            except queue.Empty: pass
            except (ValueError,TypeError,KeyError,AttributeError): log.warning('bad input',exc_info=True)
            if time.monotonic()-last_tick>.25:
                core.tick(); last_tick=time.monotonic(); Path('/tmp/gateway-health').touch()
            if time.monotonic()-last_report_tick>5:
                core.reports.tick(discovery.destination, discovery.coreiot_destination)
                last_report_tick=time.monotonic()
            if time.monotonic()-last_prune>3600:
                store.prune(); last_prune=time.monotonic(); log.info('outbox=%s',store.pending())
    finally:
        with core.lock:
            for n,z in core.zones.items(): z.mode='OFF'; core._stop(n,'shutdown',force=True)
        time.sleep(1); platforms.stop(); broker.stop()
if __name__=='__main__': main()
