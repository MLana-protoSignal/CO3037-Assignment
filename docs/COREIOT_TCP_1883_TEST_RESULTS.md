# CoreIoT TCP/1883 – Test results

Command in the offline authoring environment:

```bash
PYTHONPATH=/path/to/temporary_paho_shim:. python -m pytest tests/ -q
```

Result: **67 passed** (including 8 new tests in `test_mqtt_coreiot_1883.py` and one additional config/demo regression test).

The environment did not have `paho-mqtt` installed and could not download it, so a **temporary stand-in import module** was used only for running these tests. Unit tests explicitly mock MQTT transport and packets; no live CoreIoT broker / Windows Docker or real Paho socket integration was tested. The shim is **not shipped** with this ZIP; users should install the real `paho-mqtt==2.1.0` from `requirements.txt` in their own deployment image.

Verified by these offline tests:

- CoreIoT `tls: false` allowed; ThingsBoard Cloud `tls: false` still rejected.
- Demo config CoreIoT `app.coreiot.io:1883` and only `node_01`.
- MQTT factory does not call TLS methods when `tls: false`, but calls `tls_set_context` when true.
- Success and rejected CONNACK update connection state and logs without printing password.
- QoS 1 telemetry publish obtains PUBACK and deletes SQLite outbox row.
- Publish error and PUBACK timeout keep outbox row for retry.
- Missing basic password does not fall back to legacy token.
- SQLite outbox destinations remain independent.
- Other existing project tests passed (AI logic, gateway, irrigation, asset generation).

Not verified:

- CoreIoT's actual support for MQTT Basic on `app.coreiot.io:1883`.
- Real network and packet interoperability with CoreIoT or Docker Desktop on Windows.
- Actual CoreIoT Device `Latest telemetry` updates; must be checked on CoreIoT UI.
