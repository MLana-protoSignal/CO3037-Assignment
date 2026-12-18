"""Generate local credentials and TLS certificate. Safe to rerun; never overwrites."""
import datetime as dt, ipaddress, os, secrets
from pathlib import Path
from cryptography import x509
from cryptography.x509.oid import NameOID, ExtendedKeyUsageOID
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
ROOT=Path(__file__).resolve().parents[1]

def write(path,data,private=False):
    if path.exists(): raise FileExistsError(path)
    path.write_bytes(data)
    if private and os.name!='nt': path.chmod(0o600)

def generate_radio_key():
    key = ROOT/'secrets/espnow_key.h'
    key.parent.mkdir(parents=True, exist_ok=True)
    if not key.exists():
        data = ''.join(f'\\x{byte:02x}' for byte in secrets.token_bytes(32))
        write(key, f'#pragma once\n#define ESPNOW_SHARED_KEY "{data}"\n'.encode(), True)

def generate():
    generate_radio_key()
    env=ROOT/'.env'; tls=ROOT/'secrets/tls'; tls.mkdir(parents=True,exist_ok=True)
    if not env.exists():
        keys=('MQTT_GATEWAY_PASSWORD','MQTT_BRIDGE_PASSWORD','POSTGRES_PASSWORD')
        write(env,(''.join(k+'='+secrets.token_urlsafe(32)+'\n' for k in keys)+'GATEWAY_CONFIG_FILE=./config/gateway.yaml\n').encode(),True)
    tokens=ROOT/'secrets/platform-tokens.env'
    if not tokens.exists(): write(tokens,b'# Generated device credentials. Never commit.\n',True)
    basic=ROOT/'secrets/coreiot-basic.env'
    if not basic.exists():
        write(basic,("# CoreIoT MQTT Basic device credentials; edit locally, never commit.\n"
                     "# COREIOT_USERNAME_NODE_01=\n"
                     "# COREIOT_PASSWORD_NODE_01=\n"
                     "# COREIOT_CLIENT_ID_NODE_01=\n"
                     "# Repeat for each node; client ID optional if not configured on CoreIoT.\n"
                     "# Optional Gateway Device for automatic ESP-NOW device registration.\n"
                     "# COREIOT_GATEWAY_USERNAME=\n"
                     "# COREIOT_GATEWAY_PASSWORD=\n"
                     "# COREIOT_GATEWAY_CLIENT_ID=\n").encode(),True)
    paths=[tls/x for x in ('ca.crt','server.crt','server.key')]
    if all(p.exists() for p in paths): return
    if any(p.exists() for p in paths): raise RuntimeError('incomplete TLS files: back up then remove all three to regenerate')
    now=dt.datetime.now(dt.timezone.utc); start=now-dt.timedelta(days=1)
    ca_key=rsa.generate_private_key(public_exponent=65537,key_size=3072); server_key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    ca_name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'Irrigation Gateway Local CA')]); server_name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'mosquitto')])
    ca=(x509.CertificateBuilder().subject_name(ca_name).issuer_name(ca_name).public_key(ca_key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(start).not_valid_after(now+dt.timedelta(days=3650)).add_extension(x509.BasicConstraints(ca=True,path_length=0),critical=True).add_extension(x509.KeyUsage(False,False,False,False,False,True,True,False,False),critical=True).sign(ca_key,hashes.SHA256()))
    cert=(x509.CertificateBuilder().subject_name(server_name).issuer_name(ca_name).public_key(server_key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(start).not_valid_after(now+dt.timedelta(days=825)).add_extension(x509.BasicConstraints(ca=False,path_length=None),critical=True).add_extension(x509.SubjectAlternativeName([x509.DNSName('mosquitto'),x509.DNSName('localhost'),x509.IPAddress(ipaddress.ip_address('127.0.0.1'))]),critical=False).add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),critical=False).sign(ca_key,hashes.SHA256()))
    write(paths[0],ca.public_bytes(serialization.Encoding.PEM)); write(paths[1],cert.public_bytes(serialization.Encoding.PEM)); write(paths[2],server_key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()),True)
    # CA private key is intentionally discarded; rotation regenerates CA + server cert together.
if __name__=='__main__': generate(); print('Local credentials and TLS files ready. Protect .env and secrets/.')
