"""Load only bridge credentials into host process, then launch serial or simulation."""
import os, sys, runpy
from pathlib import Path
from dotenv import dotenv_values
root=Path(__file__).resolve().parents[1]; os.chdir(root); sys.path.insert(0,str(root))
cfg=dotenv_values(root/'.env')
if not cfg.get('MQTT_BRIDGE_PASSWORD'): raise SystemExit('Run scripts/setup.ps1 first')
os.environ['MQTT_BRIDGE_PASSWORD']=cfg['MQTT_BRIDGE_PASSWORD']; os.environ['MQTT_HOST']='localhost'; os.environ['MQTT_PORT']='8883'; os.environ['MQTT_CA']=str(root/'secrets/tls/ca.crt')
if len(sys.argv)<2 or sys.argv[1] not in ('serial','sim'): raise SystemExit('Usage: scripts/run_host.py serial --port COM5 | sim [--config ...]')
mode=sys.argv.pop(1); runpy.run_module('serial_bridge.bridge' if mode=='serial' else 'simulator.device',run_name='__main__')
