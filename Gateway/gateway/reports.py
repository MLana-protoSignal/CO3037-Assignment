"""Store the shared recipient for CoreIoT Sub-Node telemetry."""
import re

from gateway.protocol import dumps, loads

METHODS = ('getEmailReport', 'setEmailReport', 'cancelEmailReport')


class EmailReports:
    def __init__(self, store):
        self.store = store
        with store.tx() as db:
            # Remove pending summaries from gateways upgraded to per-node telemetry.
            db.execute("DELETE FROM outbox WHERE kind='email_report'")

    def _load_recipient(self, db):
        row = db.execute("SELECT value FROM meta WHERE key='email_report'").fetchone()
        return loads(row[0])['email'] if row else ''

    def recipient(self):
        with self.store.tx() as db:
            return self._load_recipient(db)

    def rpc(self, method, params):
        with self.store.tx() as db:
            if method == 'setEmailReport':
                email = params.get('email')
                if not isinstance(email, str) or len(email) > 254 or not re.fullmatch(r'[^\s@,;<>]+@[^\s@,;<>]+\.[^\s@,;<>]+', email.strip()):
                    return {'ok': False, 'error': 'invalid_email'}
                email = email.strip()
            elif method == 'cancelEmailReport':
                email = ''
            else:
                return {'ok': True, 'email': self._load_recipient(db)}
            db.execute("INSERT OR REPLACE INTO meta VALUES('email_report',?)", (dumps({'email': email}),))
        return {'ok': True, 'email': email}
