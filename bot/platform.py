"""Platforma qatı (yalnız Python standart kitabxanası + SQLite):

* audit jurnalı      — kim, nə, hansı obyekt, nəticə, correlation_id; sirlər heç vaxt yazılmır
* domen hadisələri   — PackageActivated, QuoteCreated, ... ; transactional outbox + idempotent istehlakçılar
* fon işçisi         — high / normal / low prioritet növbələri, retry + eksponensial gecikmə, dead-letter
* keş (CAG)          — TTL + versiya; hadisə ilə etibarsızlaşdırma. Hesab/balans məlumatı HEÇ VAXT keşlənmir
* metriklər          — gecikmə, xəta, keş hit/miss, növbə uzunluğu, model gecikməsi (/metrics)

Niyə Redis/Celery/PostgreSQL deyil: tək prosesli, asılılıqsız server (Windows, Cloudflare tuneli). Eyni
məsuliyyətlər burada abstraksiya ilə ayrılıb: istehsalda bu sinifləri Redis/Celery/Postgres adapterləri ilə
əvəz etmək olar, çağıran kod dəyişmir.

Ödəniş/aktivləşdirmə sinxron qalır: hadisə yalnız hesab xidməti alışı TƏSDİQLƏYƏNDƏN sonra yaranır,
növbəyə düşmüş iş heç vaxt "uğurlu alış" sayılmır.
"""
import collections
import heapq
import itertools
import json
import os
import re
import sqlite3
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = os.getenv("PLATFORM_DB", os.path.join(os.getenv("STATE_DIR") or str(ROOT), "platform.sqlite3"))

# ---------------------------------------------------------------- sirlərin gizlədilməsi
_SECRET_KEYS = re.compile(r"token|secret|password|authorization|api[_-]?key|bearer|card|pin", re.I)
_SECRET_VALS = [re.compile(p) for p in (r"sk_[A-Za-z0-9]{16,}", r"AIza[0-9A-Za-z_\-]{20,}", r"sk-[A-Za-z0-9_\-]{16,}",
                                        r"Bearer\s+[A-Za-z0-9._\-]+", r"\b\d{13,19}\b")]


def redact(obj):
    """Audit/log üçün: açar adı həssasdırsa dəyəri gizlədir, mətndə açar formasında dəyərləri silir."""
    if isinstance(obj, dict):
        return {k: ("***" if _SECRET_KEYS.search(str(k)) else redact(v)) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [redact(v) for v in obj]
    if isinstance(obj, str):
        s = obj
        for rx in _SECRET_VALS:
            s = rx.sub("***", s)
        return s
    return obj


# ---------------------------------------------------------------- saxlama
class _Store:
    kind = "sqlite"

    def __init__(self, path=DB_PATH):
        self.lock = threading.Lock()
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS audit_log(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, actor_type TEXT, actor_id TEXT,
            action TEXT, target TEXT, result TEXT, correlation_id TEXT, request_id TEXT, meta TEXT);
        CREATE INDEX IF NOT EXISTS ix_audit_corr ON audit_log(correlation_id);
        -- audit jurnalı yalnız əlavə olunur: dəyişmək və silmək qadağandır
        CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_log BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;
        CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_log BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;
        CREATE TABLE IF NOT EXISTS outbox(id INTEGER PRIMARY KEY AUTOINCREMENT, event_id TEXT UNIQUE, name TEXT, version INTEGER,
            payload TEXT, ts REAL, status TEXT DEFAULT 'pending', attempts INTEGER DEFAULT 0, last_error TEXT);
        CREATE TABLE IF NOT EXISTS consumed(consumer TEXT, event_id TEXT, ts REAL, PRIMARY KEY(consumer, event_id));
        CREATE TABLE IF NOT EXISTS dead_letter(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, kind TEXT, name TEXT, payload TEXT, error TEXT);
        """)
        from .infra import SQLITE_SCHEMA_V2
        self.db.executescript(SQLITE_SCHEMA_V2)

    def exec(self, sql, args=()):
        with self.lock:
            return self.db.execute(sql, args)

    def all(self, sql, args=()):
        with self.lock:
            return self.db.execute(sql, args).fetchall()


_store = None
_store_lock = threading.Lock()


DB_STATUS = {"kind": None, "postgres": "not_configured"}


def store():
    """DATABASE_URL varsa PostgreSQL, yoxdursa və ya əlçatan deyilsə SQLite."""
    global _store
    with _store_lock:
        if _store is None:
            from . import infra
            pg, st = infra.open_postgres()
            DB_STATUS["postgres"] = st
            _store = pg or _Store()
            DB_STATUS["kind"] = _store.kind
        return _store


# ---------------------------------------------------------------- metriklər
class Metrics:
    def __init__(self):
        self.lock = threading.Lock()
        self.counters = collections.Counter()
        self.lat = collections.defaultdict(lambda: collections.deque(maxlen=500))

    SHARED = ("biz.", "support.", "events.", "queue.dead_letter", "celery.")

    def inc(self, name, n=1):
        with self.lock:
            self.counters[name] += n
        if name.startswith(self.SHARED):  # Celery işçisi ilə server arasında paylaşılan sayğaclar (Redis varsa)
            from . import infra
            r = infra.redis_client()
            if r is not None:
                try:
                    r.hincrby("hp:metrics", name, n)
                except Exception as e:  # noqa: BLE001
                    infra.redis_failed(e)

    def observe(self, name, ms):
        with self.lock:
            self.lat[name].append(float(ms))

    def snapshot(self):
        with self.lock:
            out = {"counters": dict(self.counters), "latency_ms": {}}
            for k, v in self.lat.items():
                if v:
                    s = sorted(v)
                    out["latency_ms"][k] = {"n": len(s), "p50": round(s[len(s) // 2]), "p95": round(s[min(len(s) - 1, int(len(s) * .95))]),
                                            "max": round(s[-1])}
            from . import infra
            r = infra.redis_client()
            if r is not None:
                try:
                    out["shared"] = {k: int(v) for k, v in (r.hgetall("hp:metrics") or {}).items()}
                except Exception as e:  # noqa: BLE001
                    infra.redis_failed(e)
            hits, miss = self.counters.get("cache.hit", 0), self.counters.get("cache.miss", 0)
            out["cache_hit_ratio"] = round(hits / (hits + miss), 3) if hits + miss else None
            return out


metrics = Metrics()


# ---------------------------------------------------------------- audit
def audit(action, actor_type="system", actor_id="", target="", result="ok", correlation_id="", request_id="", **meta):
    """Audit yazısı fon növbəsində (low) yazılır ki, istifadəçi cavabını gecikdirməsin."""
    row = [time.time(), actor_type, str(actor_id)[:80], action, str(target)[:120], result, str(correlation_id)[:120],
           str(request_id)[:120], json.dumps(redact(meta), ensure_ascii=False)[:2000]]
    task("hp.write_audit", row, priority="low")


def write_audit(row):
    store().exec("INSERT INTO audit_log(ts,actor_type,actor_id,action,target,result,correlation_id,request_id,meta) "
                 "VALUES(?,?,?,?,?,?,?,?,?)", tuple(row))


def audit_query(correlation_id=None, limit=100):
    if correlation_id:
        rows = store().all("SELECT ts,actor_type,actor_id,action,target,result,correlation_id,request_id,meta FROM audit_log "
                           "WHERE correlation_id=? ORDER BY id DESC LIMIT ?", (correlation_id, limit))
    else:
        rows = store().all("SELECT ts,actor_type,actor_id,action,target,result,correlation_id,request_id,meta FROM audit_log "
                           "ORDER BY id DESC LIMIT ?", (limit,))
    keys = ("ts", "actor_type", "actor_id", "action", "target", "result", "correlation_id", "request_id", "meta")
    return [dict(zip(keys, r[:-1]), meta=json.loads(r[-1] or "{}")) for r in rows]


# ---------------------------------------------------------------- fon işçisi (Celery-lite)
PRIORITY = {"high": 0, "normal": 1, "low": 2}


class Worker:
    """Prioritet növbəli fon işçisi. Retry: eksponensial gecikmə; limit bitəndə dead-letter."""

    def __init__(self, threads=2, max_retries=3, base_delay=0.5, autostart=True):
        self.q, self.cv, self.seq = [], threading.Condition(), itertools.count()
        self.max_retries, self.base_delay = max_retries, base_delay
        self.threads = threads
        self.started = False
        self.autostart = autostart
        self.running = 0

    def start(self):
        with self.cv:
            if self.started:
                return
            self.started = True
        for i in range(self.threads):
            threading.Thread(target=self._loop, name=f"bg-worker-{i}", daemon=True).start()

    def submit(self, name, fn, priority="normal", delay=0.0, attempt=0):
        if not self.started and self.autostart:
            self.start()
        with self.cv:
            heapq.heappush(self.q, (PRIORITY.get(priority, 1), time.time() + delay, next(self.seq), name, fn, priority, attempt))
            metrics.inc(f"queue.submitted.{priority}")
            self.cv.notify()

    def qsize(self):
        with self.cv:
            c = collections.Counter(item[5] for item in self.q)
            return {p: c.get(p, 0) for p in PRIORITY}

    def _loop(self):
        while True:
            with self.cv:
                while True:
                    now = time.time()
                    ready = [i for i, it in enumerate(self.q) if it[1] <= now]
                    if ready:
                        best = min(ready, key=lambda i: (self.q[i][0], self.q[i][1], self.q[i][2]))
                        item = self.q.pop(best)
                        heapq.heapify(self.q)
                        break
                    wait = min((it[1] for it in self.q), default=now + 5) - now
                    self.cv.wait(timeout=max(0.05, min(wait, 5)))
                self.running += 1
            _, _, _, name, fn, priority, attempt = item
            t0 = time.monotonic()
            try:
                fn()
                metrics.inc(f"queue.done.{priority}")
            except Exception as e:  # noqa: BLE001
                metrics.inc("queue.failed")
                if attempt + 1 < self.max_retries:
                    metrics.inc("queue.retried")
                    self.submit(name, fn, priority, delay=self.base_delay * (2 ** attempt), attempt=attempt + 1)
                else:
                    metrics.inc("queue.dead_letter")
                    try:
                        store().exec("INSERT INTO dead_letter(ts,kind,name,payload,error) VALUES(?,?,?,?,?)",
                                     (time.time(), "task", name, "", redact(str(e))[:500]))
                    except Exception:  # noqa: BLE001
                        pass
            finally:
                metrics.observe(f"queue.{priority}", (time.monotonic() - t0) * 1000)
                with self.cv:
                    self.running -= 1

    def drain(self, timeout=5.0):
        """Testlər üçün: növbə boşalana qədər gözlə."""
        end = time.time() + timeout
        while time.time() < end:
            with self.cv:
                if not self.q and self.running == 0:
                    return True
            time.sleep(0.02)
        return False


worker = Worker()

# ---------------------------------------------------------------- tapşırıq marşrutu: Celery varsa ora, yoxsa proses daxili işçi
TASKS = {}


def task(name, *args, priority="normal"):
    """Adlı fon tapşırığı. CELERY_BROKER_URL varsa Celery növbəsinə (queue = priority), yoxsa proses daxili işçiyə.
    Broker xətası abunəçiyə təsir etmir: tapşırıq proses daxili işçiyə düşür."""
    from . import infra
    app = infra.celery_app()
    if app is not None:
        try:
            app.send_task(name, args=list(args), queue=priority)
            metrics.inc(f"queue.celery.{priority}")
            return "celery"
        except Exception as e:  # noqa: BLE001
            infra.celery_failed(e)
            metrics.inc("celery.send_error")
    fn = TASKS[name]
    worker.submit(name, lambda: fn(*args), priority=priority)
    return "local"


def archive_message(session_id, request_id, role, text):
    """Davamlı söhbət tarixçəsi (PostgreSQL / SQLite). Təkrar sorğu dublikat yaratmır."""
    store().exec("INSERT OR IGNORE INTO conversation_messages(session_id,request_id,role,text,ts) VALUES(?,?,?,?,?)",
                 (session_id, request_id, role, redact(str(text))[:4000], time.time()))


def record_transaction(e):
    """Maliyyə snapshot-u: ödəniş anındakı qiymət və bölgü saxlanır, sonradan tarif qiyməti dəyişsə də yenidən yazılmır."""
    from .engine import PACKS
    pid = e.get("pack_id")
    store().exec("INSERT OR IGNORE INTO transactions(receipt_id,session_id,pack_id,pack_name,price_q,paid_mobile_q,paid_wallet_q,"
                 "currency,days,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                 (e.get("receipt_id"), e.get("session_id"), pid, PACKS.get(pid, (0, 0, 0, pid))[3], int(e.get("price_q") or 0),
                  int(e.get("paid_mobile_q") or 0), int(e.get("paid_wallet_q") or 0), "AZN", int(e.get("days") or 0), time.time()))


def seed_tariffs():
    """Tarif kataloqunu həyat dövrü sahələri ilə yazır. Dağıdıcı deyil: mövcud sətir silinmir, yalnız yenisi əlavə olunur."""
    from . import engine
    now = time.time()
    rows = [(t[0], t[1], "tariff", t[2], t[3], t[4], True, True, "DM/PP") for t in engine.CATALOG_TARIFFS]
    rows += [(p[0], p[1], "pack", p[2], p[3], p[4], True, True, p[0]) for p in engine.CATALOG_PACKS]
    rows += [(code, "Köhnə tarif (" + code + ")", "legacy_tariff", None, None, None, True, False, code)
             for code in sorted(set(engine.LEGACY_TARIFFS.values()))]
    for r in rows:
        store().exec("INSERT OR IGNORE INTO tariffs(code,name,kind,gb,days,price_q,is_active,available_for_new_users,kb_source,"
                     "valid_from,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (*r, now, now, now))


def analytics_rollup():
    """Gündəlik analitika (aşağı prioritet, dövri): əməliyyatlar və operator müraciətləri."""
    day = time.strftime("%Y-%m-%d")
    start = time.mktime(time.strptime(day, "%Y-%m-%d"))
    tx = store().all("SELECT COUNT(*), COALESCE(SUM(price_q),0) FROM transactions WHERE created_at>=?", (start,))[0]
    ho = store().all("SELECT COUNT(*) FROM audit_log WHERE action='support.handoff_requested' AND ts>=?", (start,))[0][0]
    for metric, value in (("activations", tx[0]), ("revenue_q", tx[1]), ("handoffs", ho)):
        store().exec("INSERT INTO analytics_rollup(day,metric,value,updated_at) VALUES(?,?,?,?) "
                     "ON CONFLICT(day,metric) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                     (day, metric, float(value), time.time()))
    return {"day": day, "activations": tx[0], "revenue_q": tx[1], "handoffs": ho}


_rl_mem = collections.defaultdict(list)


def rate_limited(key, limit=30, window=60):
    """Sürət limiti (interfeys marşrutları üçün; /chat-ə tətbiq olunmur). Redis varsa paylaşılan, yoxsa yaddaşda."""
    from . import infra
    r = infra.redis_client()
    if r is not None:
        try:
            k = f"hp:rl:{key}:{int(time.time() // window)}"
            n = r.incr(k)
            if n == 1:
                r.expire(k, window + 1)
            return n > limit
        except Exception as e:  # noqa: BLE001
            infra.redis_failed(e)
    now = time.time()
    lst = [t for t in _rl_mem[key] if t > now - window]
    lst.append(now)
    _rl_mem[key] = lst
    return len(lst) > limit


# ---------------------------------------------------------------- domen hadisələri + outbox
_consumers = collections.defaultdict(list)


def on(event_name, consumer_name):
    """İstehlakçı qeydiyyatı. İstehlakçı idempotentdir: eyni event_id ikinci dəfə işlənmir."""
    def deco(fn):
        _consumers[event_name].append((consumer_name, fn))
        return fn
    return deco


def emit(name, payload, event_id, version=1, priority="normal"):
    """Hadisəni əvvəl outbox-a yazır (itməsin), sonra istehlakçılara fon növbəsində paylayır.
    event_id unikal olmalıdır (məs. qəbz nömrəsi): təkrar emit heç nəyi təkrarlamır."""
    p = json.dumps(redact(payload), ensure_ascii=False)
    try:
        store().exec("INSERT INTO outbox(event_id,name,version,payload,ts) VALUES(?,?,?,?,?)", (event_id, name, version, p, time.time()))
    except sqlite3.IntegrityError:
        metrics.inc("events.duplicate_emit")
        return False
    metrics.inc(f"events.{name}")
    task("hp.dispatch_event", event_id, priority=priority)
    return True


def _dispatch(event_id):
    row = store().all("SELECT name,payload,attempts FROM outbox WHERE event_id=?", (event_id,))
    if not row:
        return
    name, payload, attempts = row[0]
    data = json.loads(payload)
    errors = []
    for cname, fn in _consumers.get(name, []):
        if store().all("SELECT 1 FROM consumed WHERE consumer=? AND event_id=?", (cname, event_id)):
            continue  # idempotent: artıq işlənib
        try:
            fn(data)
            store().exec("INSERT OR IGNORE INTO consumed(consumer,event_id,ts) VALUES(?,?,?)", (cname, event_id, time.time()))
        except Exception as e:  # noqa: BLE001
            errors.append(f"{cname}: {e}")
    if errors:
        store().exec("UPDATE outbox SET attempts=attempts+1, last_error=? WHERE event_id=?", (redact("; ".join(errors))[:500], event_id))
        raise RuntimeError("; ".join(errors))  # işçi retry edəcək; limitdən sonra dead-letter
    store().exec("UPDATE outbox SET status='done' WHERE event_id=?", (event_id,))


def replay_pending():
    """Server yenidən başlayanda: outbox-da qalan (göndərilməmiş) hadisələri yenidən paylayır."""
    for (eid,) in store().all("SELECT event_id FROM outbox WHERE status='pending' ORDER BY id LIMIT 500"):
        task("hp.dispatch_event", eid, priority="normal")


# ---------------------------------------------------------------- keş (CAG) + etibarsızlaşdırma
class Cache:
    """TTL + versiya ilə keş. Yalnız ictimai/sabit məlumat (bilik bazası axtarışı, kataloq) üçündür.
    Hesab, balans, paket vəziyyəti heç vaxt keşlənmir: onlar həmişə hesab xidmətindən oxunur."""

    def __init__(self, ttl=float(os.getenv("CACHE_TTL_S", "600")), maxsize=512):
        self.ttl, self.maxsize = ttl, maxsize
        self.data = collections.OrderedDict()
        self.versions = collections.Counter()
        self.lock = threading.Lock()

    def _key(self, ns, key):
        return (ns, self.versions[ns], key)

    @staticmethod
    def _r():
        from . import infra
        return infra.redis_client() if os.getenv("CACHE_BACKEND", "redis") == "redis" else None

    def _rkey(self, r, ns, key):
        ver = r.get(f"hp:cachever:{ns}") or "0"
        import hashlib
        return f"hp:cache:{ns}:{ver}:{hashlib.sha1(repr(key).encode('utf-8')).hexdigest()[:16]}"

    def get(self, ns, key):
        r = self._r()
        if r is not None:
            try:
                raw = r.get(self._rkey(r, ns, key))
                metrics.inc("cache.hit" if raw is not None else "cache.miss")
                if raw is not None:
                    return json.loads(raw)
                return None
            except Exception as e:  # noqa: BLE001
                from . import infra
                infra.redis_failed(e)
        with self.lock:
            k = self._key(ns, key)
            hit = self.data.get(k)
            if hit and hit[0] > time.time():
                self.data.move_to_end(k)
                metrics.inc("cache.hit")
                return hit[1]
            metrics.inc("cache.miss")
            return None

    def set(self, ns, key, value, ttl=None):
        r = self._r()
        if r is not None:
            try:
                r.set(self._rkey(r, ns, key), json.dumps(value, ensure_ascii=False), ex=int(ttl or self.ttl))
                return
            except Exception as e:  # noqa: BLE001
                from . import infra
                infra.redis_failed(e)
        with self.lock:
            self.data[self._key(ns, key)] = (time.time() + (ttl or self.ttl), value)
            while len(self.data) > self.maxsize:
                self.data.popitem(last=False)

    def invalidate(self, ns):
        """Ad sahəsinin versiyasını artırır: köhnə yazılar dərhal etibarsız olur (Redis-də və yaddaşda)."""
        r = self._r()
        if r is not None:
            try:
                r.incr(f"hp:cachever:{ns}")
            except Exception as e:  # noqa: BLE001
                from . import infra
                infra.redis_failed(e)
        with self.lock:
            self.versions[ns] += 1
            metrics.inc(f"cache.invalidate.{ns.split(':')[0]}")


cache = Cache()


# ---------------------------------------------------------------- sağlamlıq
def health():
    try:
        store().all("SELECT 1")
        db = "ok"
    except Exception as e:  # noqa: BLE001
        db = f"error: {type(e).__name__}"
    pending = store().all("SELECT COUNT(*) FROM outbox WHERE status='pending'")[0][0] if db == "ok" else None
    dead = store().all("SELECT COUNT(*) FROM dead_letter")[0][0] if db == "ok" else None
    from . import infra
    return {"db": db, "db_kind": DB_STATUS["kind"], "postgres": DB_STATUS["postgres"], "redis": infra.redis_status(),
            "celery": infra.celery_status(ping_workers=True), "worker": "running" if worker.started else "idle",
            "queue": worker.qsize(), "outbox_pending": pending, "dead_letter": dead}


TASKS.update({"hp.write_audit": write_audit, "hp.dispatch_event": lambda eid: _dispatch(eid),
              "hp.archive_message": archive_message, "hp.analytics_rollup": analytics_rollup})
