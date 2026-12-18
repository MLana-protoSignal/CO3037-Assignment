"""Schedule a shared ESP-NOW email summary for the CoreIoT rule chain."""
import re
from datetime import datetime, timezone

from gateway.protocol import dumps, loads, now_ms

METHODS = ('getEmailReport', 'setEmailReport', 'cancelEmailReport')
REPORT_KIND = 'email_report'
INTERVAL_MS = 3_600_000


class EmailReports:
    def __init__(self, store):
        self.store = store

    def is_pending(self, row_id):
        with self.store.tx() as db:
            return db.execute('SELECT 1 FROM outbox WHERE id=? AND kind=?',
                              (row_id, REPORT_KIND)).fetchone() is not None

    def _load(self, db):
        row = db.execute("SELECT value FROM meta WHERE key='email_report'").fetchone()
        return loads(row[0]) if row else {'email': ''}

    def _save(self, db, state):
        db.execute("INSERT OR REPLACE INTO meta VALUES('email_report',?)", (dumps(state),))

    def rpc(self, method, params):
        with self.store.tx() as db:
            state = self._load(db)
            if method == 'setEmailReport':
                email = params.get('email')
                if not isinstance(email, str) or len(email) > 254 or not re.fullmatch(r'[^\s@,;<>]+@[^\s@,;<>]+\.[^\s@,;<>]+', email.strip()):
                    return {'ok': False, 'error': 'invalid_email'}
                if state['email'] != email.strip():
                    state = {'email': email.strip(), 'next_at': now_ms() + INTERVAL_MS}
                    self._clear_pending(db)
                    self._save(db, state)
            elif method == 'cancelEmailReport':
                state = {'email': ''}
                self._clear_pending(db)
                self._save(db, state)
        return {'ok': True, 'email': state['email']}

    def _clear_pending(self, db):
        db.execute('DELETE FROM outbox WHERE kind=?', (REPORT_KIND,))

    def tick(self, scope, destination):
        if not destination:
            return
        now = now_ms()
        with self.store.tx() as db:
            state = self._load(db)
            if not state['email']:
                return
            due = state.get('next_at')
            if due is None:
                state['next_at'] = now + INTERVAL_MS
                self._save(db, state)
                return
            if now < due:
                return
            state['next_at'] = due + ((now - due) // INTERVAL_MS + 1) * INTERVAL_MS
            self._save(db, state)
            rows = db.execute('''SELECT peers.mac, latest.ts, latest.body
                                 FROM espnow_peers AS peers LEFT JOIN espnow_latest AS latest
                                 USING (scope, mac) WHERE peers.scope=? ORDER BY peers.mac''',
                              (scope,)).fetchall()
            if not rows:
                return
            lines = []
            for mac, stamp, body in rows:
                if body is None:
                    lines.append(f'{mac} | No sample received')
                    continue
                values = loads(body)
                temperature = values.get('temperature')
                humidity = values.get('air_humidity')
                temperature_text = 'N/A' if temperature is None else f'{temperature} °C'
                humidity_text = 'N/A' if humidity is None else f'{humidity}%'
                soil = values.get('soil_moisture')
                pump = values.get('pump_time', 0)
                sample_time = datetime.fromtimestamp(stamp / 1000, timezone.utc).isoformat(timespec='seconds')
                lines.append(
                    f'{mac} | {sample_time} | Temperature {temperature_text} | '
                    f'Air humidity {humidity_text} | Soil moisture {soil}% | Pump {pump} s'
                )
            payload = {'ts': now, 'values': {
                'report_type': 'espnow_summary',
                'report_id': str(now),
                'email': state['email'],
                'node_count': len(rows),
                'report_body': '\n'.join(lines),
            }}
            db.execute('DELETE FROM outbox WHERE dest=? AND kind=?', (destination, REPORT_KIND))
            self.store._enqueue(db, destination, 'espnow_master', REPORT_KIND, payload, 1)

