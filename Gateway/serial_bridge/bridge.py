"""Windows host program: python -m serial_bridge.bridge --port COM5."""
import argparse, logging, time
import serial
from gateway.protocol import MAX_FRAME, loads, dumps, now_ms
from serial_bridge.transport import HostTransport

def encode_command(c, ttl):
    action = c['action']
    if action == 'SCAN_ESPNOW':
        line = f"{action} {c['command_id']} {ttl}"
    elif action in ('PAIR_ESPNOW', 'UNPAIR_ESPNOW'):
        line = f"{action} {c['command_id']} {ttl} {c['mac']}"
    elif 'mac' in c:
        value = c['interval_min'] if action == 'SET_POLL' else c.get('duration_sec', 0)
        line = f"CTRL_ESPNOW {c['command_id']} {ttl} {c['mac']} {action} {value}"
    else:
        line = dumps({**c, 'ttl_ms': ttl})
    return (line+'\n').encode()

def run(port,baud):
    t=HostTransport(); t.start()
    try:
        while True:
            try:
                with serial.Serial(port,baudrate=baud,timeout=.05,write_timeout=.5) as s:
                    s.reset_input_buffer(); s.reset_output_buffer(); t.attach(True); logging.info('UART connected %s',port)
                    buf=bytearray(); discard=False
                    while True:
                        t.status()
                        c=t.next_command()
                        if c:
                            # Remaining TTL is for firmware; absolute timestamp is host clock only.
                            ttl=c['expires_at_ms']-now_ms()
                            if ttl>0:
                                s.write(encode_command(c,ttl))
                        data=s.read(min(max(s.in_waiting,1),1024))
                        for b in data:
                            if b==10:
                                if buf and not discard:
                                    try: t.publish(loads(bytes(buf).strip()))
                                    except (ValueError,UnicodeError): logging.warning('discard malformed UART frame')
                                buf.clear(); discard=False
                            elif not discard:
                                if len(buf)>=MAX_FRAME: buf.clear(); discard=True
                                else: buf.append(b)
            except (serial.SerialException,OSError):
                t.attach(False); logging.warning('UART unavailable; retrying',exc_info=True); time.sleep(2)
    except KeyboardInterrupt: pass
    finally: t.close()

def main():
    p=argparse.ArgumentParser(); p.add_argument('--port',required=True); p.add_argument('--baud',type=int,default=115200); a=p.parse_args()
    logging.basicConfig(level=logging.INFO); run(a.port,a.baud)
if __name__=='__main__': main()
