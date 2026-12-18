import sqlite3, threading
from contextlib import contextmanager
from gateway.protocol import dumps, loads, now_ms
class Store:
    def __init__(self,path,limit=100000,retention_days=90):
        self.lock=threading.RLock(); self.db=sqlite3.connect(path,check_same_thread=False); self.db.row_factory=sqlite3.Row
        self.limit=limit; self.retention=retention_days
        self.db.executescript('''PRAGMA journal_mode=WAL; PRAGMA synchronous=FULL;
        CREATE TABLE IF NOT EXISTS seen(node TEXT,boot TEXT,seq INTEGER,ts INTEGER,PRIMARY KEY(node,boot,seq));
        CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY,ts INTEGER,node TEXT,kind TEXT,body TEXT);
        CREATE INDEX IF NOT EXISTS history_ts ON history(ts);
        CREATE TABLE IF NOT EXISTS config(node TEXT PRIMARY KEY, rev INTEGER, body TEXT);
        CREATE TABLE IF NOT EXISTS outbox(id INTEGER PRIMARY KEY AUTOINCREMENT,dest TEXT,node TEXT,ts INTEGER,kind TEXT,body TEXT,priority INTEGER);
        CREATE INDEX IF NOT EXISTS outbox_dest ON outbox(dest,priority,id);
        CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE IF NOT EXISTS reservations(node TEXT, ts INTEGER, seconds INTEGER);
        CREATE INDEX IF NOT EXISTS reservations_node_ts ON reservations(node,ts);
        CREATE TABLE IF NOT EXISTS rpc_nonce(scope TEXT, nonce TEXT, ts INTEGER, PRIMARY KEY(scope,nonce));
        CREATE TABLE IF NOT EXISTS espnow_peers(scope TEXT,mac TEXT,PRIMARY KEY(scope,mac));
        CREATE TABLE IF NOT EXISTS espnow_latest(scope TEXT,mac TEXT,ts INTEGER,body TEXT,PRIMARY KEY(scope,mac));
        ''')
    @contextmanager
    def tx(self):
        with self.lock, self.db: yield self.db
    def accept(self,node,boot,seq):
        with self.tx() as d:
            return d.execute('INSERT OR IGNORE INTO seen VALUES(?,?,?,?)',(node,boot,seq,now_ms())).rowcount==1
    def history(self,node,kind,body):
        with self.tx() as d: d.execute('INSERT INTO history(ts,node,kind,body) VALUES(?,?,?,?)',(now_ms(),node,kind,dumps(body)))
    def config(self,node,default):
        with self.tx() as d:
            r=d.execute('SELECT rev,body FROM config WHERE node=?',(node,)).fetchone()
            return (r['rev'],loads(r['body'])) if r else (0,default.copy())
    def save_config(self,node,rev,body):
        with self.tx() as d: d.execute('INSERT INTO config VALUES(?,?,?) ON CONFLICT(node) DO UPDATE SET rev=excluded.rev,body=excluded.body',(node,rev,dumps(body)))
    def enqueue(self,dest,node,kind,body,priority=0):
        with self.tx() as d:
            self._enqueue(d,dest,node,kind,body,priority)
    def _enqueue(self,d,dest,node,kind,body,priority):
        if kind=='attributes': d.execute('DELETE FROM outbox WHERE dest=? AND node=? AND kind=?',(dest,node,kind))
        d.execute('INSERT INTO outbox(dest,node,ts,kind,body,priority) VALUES(?,?,?,?,?,?)',(dest,node,now_ms(),kind,dumps(body),priority))
        n=d.execute('SELECT count(*) FROM outbox WHERE dest=?',(dest,)).fetchone()[0]-self.limit
        if n>0:
            d.execute('DELETE FROM outbox WHERE id IN (SELECT id FROM outbox WHERE dest=? ORDER BY priority ASC,id ASC LIMIT ?)',(dest,n))
            d.execute("INSERT INTO meta VALUES('outbox_dropped',?) ON CONFLICT(key) DO UPDATE SET value=CAST(value AS INTEGER)+?",(str(n),n))
    def espnow_peers(self,scope):
        with self.tx() as d:
            return {r['mac'] for r in d.execute('SELECT mac FROM espnow_peers WHERE scope=?',(scope,))}
    def pair_espnow(self,scope,mac):
        with self.tx() as d:
            d.execute('INSERT OR IGNORE INTO espnow_peers VALUES(?,?)',(scope,mac))
    def enqueue_espnow(self,scope,mac,boot,seq,stamp,values,*,extra_destination=None,publish=True,priority=0):
        with self.tx() as d:
            if not d.execute('SELECT 1 FROM espnow_peers WHERE scope=? AND mac=?',(scope,mac)).fetchone():
                return False
            if not d.execute('INSERT OR IGNORE INTO seen VALUES(?,?,?,?)',
                             (scope+':'+mac,boot,seq,stamp)).rowcount:
                return False
            body = {'mac':mac,'ts':stamp,'values':values}
            d.execute('''INSERT INTO espnow_latest VALUES(?,?,?,?)
                         ON CONFLICT(scope,mac) DO UPDATE SET ts=excluded.ts,body=excluded.body
                         WHERE excluded.ts>=espnow_latest.ts''', (scope,mac,stamp,dumps(values)))
            if publish:
                self._enqueue(d,scope,'espnow_master','telemetry',body,priority)
                if extra_destination:
                    self._enqueue(d,extra_destination,'espnow_master','telemetry',body,priority)
            return True
    def peek(self,dest,node):
        with self.tx() as d:
            r=d.execute('SELECT * FROM outbox WHERE dest=? AND node=? ORDER BY priority DESC,id LIMIT 1',(dest,node)).fetchone()
            return dict(r) if r else None
    def ack(self,i):
        with self.tx() as d: d.execute('DELETE FROM outbox WHERE id=?',(i,))
    def pending(self):
        with self.tx() as d: return dict(d.execute('SELECT dest,count(*) FROM outbox GROUP BY dest').fetchall())
    def prune(self):
        ts=now_ms()-self.retention*86400000
        with self.tx() as d:
            d.execute('DELETE FROM history WHERE ts<?',(ts,)); d.execute('DELETE FROM seen WHERE ts<?',(ts,)); d.execute('DELETE FROM reservations WHERE ts<?',(now_ms()-86400000,))
    def reserve(self,node,seconds,limit):
        now=now_ms()
        with self.tx() as d:
            if limit is not None:
                used=d.execute('SELECT coalesce(sum(seconds),0) FROM reservations WHERE node=? AND ts>=?',(node,now-3600000)).fetchone()[0]
                if used+seconds>limit: return False
            d.execute('INSERT INTO reservations VALUES(?,?,?)',(node,now,seconds)); return True
    def accept_rpc(self,scope,nonce):
        with self.tx() as d:
            d.execute('DELETE FROM rpc_nonce WHERE ts<?',(now_ms()-120000,))
            return d.execute('INSERT OR IGNORE INTO rpc_nonce VALUES(?,?,?)',(scope,nonce,now_ms())).rowcount==1
    def recent(self,node,kind,count=40):
        with self.tx() as d:
            rows=d.execute('SELECT ts,body FROM history WHERE node=? AND kind=? ORDER BY id DESC LIMIT ?',(node,kind,count)).fetchall()
            return [{'ts':r['ts'],'body':loads(r['body'])} for r in reversed(rows)]
