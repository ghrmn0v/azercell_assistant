"""İnfrastruktur adapterləri: PostgreSQL (pg8000), Redis, Celery. Hamısı İSTƏYƏ BAĞLIDIR.

* DATABASE_URL=postgresql://...  -> audit, outbox, söhbət arxivi, tariflər, əməliyyat snapshot-ları PostgreSQL-də
* REDIS_URL=redis://...          -> keş, paylaşılan metriklər, sürət limiti
* CELERY_BROKER_URL=redis://...  -> fon işləri Celery növbələrinə (high / normal / low)

Biri əlçatan deyilsə, sistem SQLite / yaddaş / proses daxili işçiyə keçir və bunu /health-də göstərir.
Abunəçinin /chat cavabı və ödəniş heç vaxt bu servislərdən asılı deyil.
"""
import os
import re
import sqlite3
import threading
import time
import urllib.parse

from . import envload  # noqa: F401  (.env)

_log_lock = threading.Lock()


def log(msg):
    with _log_lock:
        print(f"[INFRA] {msg}", flush=True)


# ---------------------------------------------------------------- PostgreSQL
class PgDB:
    """SQLite ilə eyni kiçik interfeys (exec/all, '?' parametrləri). Unikal pozuntu -> sqlite3.IntegrityError."""
    kind = "postgres"

    def __init__(self, url):
        import pg8000.native as pg
        self.pg = pg
        u = urllib.parse.urlsplit(url)
        self.params = dict(user=urllib.parse.unquote(u.username or "postgres"), password=urllib.parse.unquote(u.password or ""),
                           host=u.hostname or "127.0.0.1", port=u.port or 5432, database=(u.path or "/hackprop").lstrip("/") or "hackprop",
                           timeout=5)
        self.lock = threading.Lock()
        self.conn = None
        self._connect()

    def _connect(self):
        self.conn = self.pg.Connection(**self.params)

    @staticmethod
    def _translate(sql):
        s = sql.strip()
        if s.upper().startswith("INSERT OR IGNORE"):
            s = "INSERT" + s[len("INSERT OR IGNORE"):] + " ON CONFLICT DO NOTHING"
        n = iter(range(1, 1000))
        return re.sub(r"\?", lambda m: f":p{next(n)}", s)

    def _run(self, sql, args):
        q = self._translate(sql)
        params = {f"p{i + 1}": v for i, v in enumerate(args)}
        try:
            return self.conn.run(q, **params) or []
        except self.pg.DatabaseError as e:
            code = (e.args[0] or {}).get("C") if e.args and isinstance(e.args[0], dict) else ""
            msg = str(e)
            if code == "23505" or "23505" in msg:
                raise sqlite3.IntegrityError(msg) from None
            raise sqlite3.DatabaseError(msg) from None

    def exec(self, sql, args=()):
        with self.lock:
            try:
                return self._run(sql, args)
            except (self.pg.InterfaceError, OSError, ConnectionError):
                self._connect()  # bağlantı qırılıb: bir dəfə yenidən qoşul
                return self._run(sql, args)

    def all(self, sql, args=()):
        return self.exec(sql, args)

    def script(self, statements):
        with self.lock:
            for st in statements:
                self.conn.run(st)


PG_SCHEMA = [
    # versiya 1: platforma cədvəlləri
    (1, [
        """CREATE TABLE IF NOT EXISTS audit_log(id BIGSERIAL PRIMARY KEY, ts DOUBLE PRECISION, actor_type TEXT, actor_id TEXT,
            action TEXT, target TEXT, result TEXT, correlation_id TEXT, request_id TEXT, meta TEXT)""",
        "CREATE INDEX IF NOT EXISTS ix_audit_corr ON audit_log(correlation_id)",
        """CREATE OR REPLACE FUNCTION audit_append_only() RETURNS trigger AS $$
           BEGIN RAISE EXCEPTION 'audit_log is append-only'; END; $$ LANGUAGE plpgsql""",
        "DROP TRIGGER IF EXISTS audit_no_change ON audit_log",
        "CREATE TRIGGER audit_no_change BEFORE UPDATE OR DELETE ON audit_log FOR EACH ROW EXECUTE FUNCTION audit_append_only()",
        """CREATE TABLE IF NOT EXISTS outbox(id BIGSERIAL PRIMARY KEY, event_id TEXT UNIQUE, name TEXT, version INTEGER, payload TEXT,
            ts DOUBLE PRECISION, status TEXT DEFAULT 'pending', attempts INTEGER DEFAULT 0, last_error TEXT)""",
        "CREATE TABLE IF NOT EXISTS consumed(consumer TEXT, event_id TEXT, ts DOUBLE PRECISION, PRIMARY KEY(consumer, event_id))",
        "CREATE TABLE IF NOT EXISTS dead_letter(id BIGSERIAL PRIMARY KEY, ts DOUBLE PRECISION, kind TEXT, name TEXT, payload TEXT, error TEXT)",
    ]),
    # versiya 2: davamlı söhbət tarixçəsi, tariflər (həyat dövrü), əməliyyat snapshot-ları, analitika
    (2, [
        """CREATE TABLE IF NOT EXISTS conversation_messages(id BIGSERIAL PRIMARY KEY, session_id TEXT NOT NULL, request_id TEXT,
            role TEXT NOT NULL, text TEXT, ts DOUBLE PRECISION, UNIQUE(session_id, request_id, role))""",
        "CREATE INDEX IF NOT EXISTS ix_conv_sid ON conversation_messages(session_id, ts)",
        """CREATE TABLE IF NOT EXISTS tariffs(code TEXT PRIMARY KEY, name TEXT, kind TEXT, gb DOUBLE PRECISION, days INTEGER,
            price_q INTEGER, is_active BOOLEAN NOT NULL DEFAULT TRUE, available_for_new_users BOOLEAN NOT NULL DEFAULT TRUE,
            valid_from DOUBLE PRECISION, valid_until DOUBLE PRECISION, kb_source TEXT, created_at DOUBLE PRECISION, updated_at DOUBLE PRECISION)""",
        """CREATE TABLE IF NOT EXISTS transactions(receipt_id TEXT PRIMARY KEY, session_id TEXT, pack_id TEXT, pack_name TEXT,
            price_q INTEGER, paid_mobile_q INTEGER, paid_wallet_q INTEGER, currency TEXT DEFAULT 'AZN', days INTEGER,
            created_at DOUBLE PRECISION)""",
        """CREATE TABLE IF NOT EXISTS analytics_rollup(day TEXT, metric TEXT, value DOUBLE PRECISION, updated_at DOUBLE PRECISION,
            PRIMARY KEY(day, metric))""",
    ]),
]

SQLITE_SCHEMA_V2 = """
CREATE TABLE IF NOT EXISTS conversation_messages(id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL, request_id TEXT,
    role TEXT NOT NULL, text TEXT, ts REAL, UNIQUE(session_id, request_id, role));
CREATE INDEX IF NOT EXISTS ix_conv_sid ON conversation_messages(session_id, ts);
CREATE TABLE IF NOT EXISTS tariffs(code TEXT PRIMARY KEY, name TEXT, kind TEXT, gb REAL, days INTEGER, price_q INTEGER,
    is_active INTEGER NOT NULL DEFAULT 1, available_for_new_users INTEGER NOT NULL DEFAULT 1, valid_from REAL, valid_until REAL,
    kb_source TEXT, created_at REAL, updated_at REAL);
CREATE TABLE IF NOT EXISTS transactions(receipt_id TEXT PRIMARY KEY, session_id TEXT, pack_id TEXT, pack_name TEXT, price_q INTEGER,
    paid_mobile_q INTEGER, paid_wallet_q INTEGER, currency TEXT DEFAULT 'AZN', days INTEGER, created_at REAL);
CREATE TABLE IF NOT EXISTS analytics_rollup(day TEXT, metric TEXT, value REAL, updated_at REAL, PRIMARY KEY(day, metric));
"""


def pg_migrate(db):
    """Versiyalı, dağıdıcı olmayan miqrasiyalar (yalnız CREATE IF NOT EXISTS). Tətbiq olunanlar schema_migrations-da."""
    db.script(["CREATE TABLE IF NOT EXISTS schema_migrations(version INTEGER PRIMARY KEY, applied_at DOUBLE PRECISION)"])
    done = {r[0] for r in db.all("SELECT version FROM schema_migrations")}
    for ver, stmts in PG_SCHEMA:
        if ver in done:
            continue
        db.script(stmts)
        db.exec("INSERT INTO schema_migrations(version, applied_at) VALUES(?, ?)", (ver, time.time()))
        log(f"PostgreSQL miqrasiyası v{ver} tətbiq olundu")


def open_postgres():
    url = os.getenv("DATABASE_URL", "").strip()
    if not url.startswith(("postgres://", "postgresql://")):
        return None, "not_configured"
    try:
        db = PgDB(url)
        pg_migrate(db)
        log("PostgreSQL qoşuldu")
        return db, "ok"
    except Exception as e:  # noqa: BLE001
        log(f"PostgreSQL əlçatan deyil, SQLite istifadə olunur: {type(e).__name__}")
        return None, f"unavailable: {type(e).__name__}"


# ---------------------------------------------------------------- Redis
class _RedisState:
    client = None
    status = "not_configured"
    next_try = 0.0


def redis_client():
    """Qoşulu Redis klienti və ya None. Xəta olanda 30 san sonra yenidən cəhd edir (abunəçi gözləmir)."""
    url = os.getenv("REDIS_URL", "").strip()
    if not url:
        return None
    st = _RedisState
    if st.client is not None:
        return st.client
    if time.time() < st.next_try:
        return None
    try:
        import redis
        c = redis.Redis.from_url(url, socket_timeout=0.5, socket_connect_timeout=0.5, decode_responses=True)
        c.ping()
        st.client, st.status = c, "ok"
        log("Redis qoşuldu")
        return c
    except Exception as e:  # noqa: BLE001
        st.client, st.status, st.next_try = None, f"unavailable: {type(e).__name__}", time.time() + 30
        return None


def redis_failed(e):
    """Redis əməliyyatı alınmadı: klienti burax, bir müddət yaddaş rejiminə keç."""
    st = _RedisState
    st.client, st.status, st.next_try = None, f"error: {type(e).__name__}", time.time() + 30


def redis_status():
    c = redis_client()
    if c is None:
        return _RedisState.status
    try:
        c.ping()
        return "ok"
    except Exception as e:  # noqa: BLE001
        redis_failed(e)
        return _RedisState.status


# ---------------------------------------------------------------- Celery
class _CeleryState:
    app = None
    status = "not_configured"
    next_try = 0.0


def celery_app():
    """Celery tətbiqi (yalnız göndərmək üçün) və ya None. Broker əlçatan deyilsə None -> proses daxili işçi."""
    url = os.getenv("CELERY_BROKER_URL", "").strip()
    if not url:
        return None
    st = _CeleryState
    if st.app is not None:
        return st.app
    if time.time() < st.next_try:
        return None
    try:
        if url.startswith("redis"):
            import redis
            redis.Redis.from_url(url, socket_timeout=0.5, socket_connect_timeout=0.5).ping()
        from celery_app import app
        st.app, st.status = app, "ok"
        log("Celery broker qoşuldu")
        return app
    except Exception as e:  # noqa: BLE001
        st.app, st.status, st.next_try = None, f"unavailable: {type(e).__name__}", time.time() + 30
        log(f"Celery broker əlçatan deyil: {type(e).__name__}: {str(e)[:160]}")
        return None


def celery_failed(e):
    log(f"Celery-yə göndərmək alınmadı, proses daxili işçi istifadə olunur: {type(e).__name__}: {str(e)[:160]}")
    st = _CeleryState
    st.app, st.status, st.next_try = None, f"error: {type(e).__name__}", time.time() + 30


def celery_status(ping_workers=False):
    app = celery_app()
    if app is None:
        return {"broker": _CeleryState.status}
    out = {"broker": "ok"}
    try:  # növbə uzunluğu (broker-dən birbaşa): böyüyürsə, işçilər işləmir
        import redis
        b = redis.Redis.from_url(os.getenv("CELERY_BROKER_URL"), socket_timeout=0.5, socket_connect_timeout=0.5)
        out["backlog"] = {q: int(b.llen(q)) for q in ("high", "normal", "low")}
    except Exception as e:  # noqa: BLE001
        out["backlog"] = f"error: {type(e).__name__}"
    if ping_workers and os.getenv("CELERY_PING", "0") == "1":
        try:
            replies = app.control.ping(timeout=0.6) or []
            out["workers"] = sorted(k for r in replies for k in r)
        except Exception as e:  # noqa: BLE001
            out["workers"] = f"ping alınmadı ({type(e).__name__}: {str(e)[:60]})"
    return out
