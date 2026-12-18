"""Offline evaluation using the same code as startup; no MQTT or actuator."""
import argparse, json, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT))
from gateway.config import load
from ai.engine import Engine

def main():
    p=argparse.ArgumentParser(); p.add_argument('--dataset',default=str(ROOT/'datasets/cropdata_updated.csv')); p.add_argument('--config',default=str(ROOT/'config/gateway.yaml')); p.add_argument('--output'); a=p.parse_args()
    cfg=load(a.config)['ai']; cfg['dataset_path']=a.dataset; model=Engine(cfg); report=model.fit(); report['categories']=model.categories; report['ranges']=model.ranges
    text=json.dumps(report,indent=2,ensure_ascii=False); print(text)
    if a.output: Path(a.output).write_text(text+'\n',encoding='utf-8')
if __name__=='__main__': main()
