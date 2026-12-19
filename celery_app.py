"""Celery: fon tapşırıqları üçün prioritet növbələri (high / normal / low).

Windows-da işə salma (ayrı pəncərələrdə; 12_ISCILER.bat bunu edir):
    py -m celery -A celery_app worker -Q high        -n high@%h --pool=solo -l info
    py -m celery -A celery_app worker -Q normal,low  -n bg@%h   --pool=solo -l info
    py -m celery -A celery_app beat -l info          (dövri analitika)

Ödəniş və aktivləşdirmə burada DEYİL: onlar abunəçi sorğusunda sinxron qalır. Burada yalnız hadisə istehlakçıları,
audit yazıları, söhbət arxivi və analitika var. Hamısı idempotentdir (event_id / receipt_id / unikal açarlar).
"""
import os
import time

from celery import Celery, Task

from bot import envload  # noqa: F401  (.env)

BROKER = os.getenv("CELERY_BROKER_URL", "redis://127.0.0.1:6379/1")
app = Celery("hackprop", broker=BROKER, backend=os.getenv("CELERY_RESULT_BACKEND") or None)
app.conf.update(
    task_default_queue="normal",
    task_acks_late=True,                 # işçi çöksə, tapşırıq itmir
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,        # yüksək prioritetli iş gözləməsin
    task_time_limit=60, task_soft_time_limit=45,
    broker_connection_retry_on_startup=True,
    task_ignore_result=True,
    worker_enable_remote_control=False,  # Windows Redis 5.0 idarə kanalının Lua skriptini dəstəkləmir; yoxlama: növbə uzunluğu
    timezone="Asia/Baku",
    beat_schedule={"analytics-rollup": {"task": "hp.analytics_rollup", "schedule": 300.0, "options": {"queue": "low"}}},
)


class PlatformTask(Task):
    autoretry_for = (Exception,)
    retry_backoff = True          # 1, 2, 4 ... san
    retry_backoff_max = 30
    retry_jitter = True
    max_retries = 3               # sonsuz retry yoxdur

    def on_failure(self, exc, task_id, args, kwargs, einfo):
        """Bütün cəhdlər bitdi: dead-letter cədvəlinə yazılır (sirlər gizlədilmiş)."""
        from bot import platform
        try:
            platform.store().exec("INSERT INTO dead_letter(ts,kind,name,payload,error) VALUES(?,?,?,?,?)",
                                  (time.time(), "celery", self.name, platform.redact(str(args))[:500], platform.redact(str(exc))[:500]))
            platform.metrics.inc("queue.dead_letter")
        except Exception:  # noqa: BLE001
            pass


@app.task(name="hp.dispatch_event", base=PlatformTask)
def dispatch_event(event_id):
    from bot import platform, events  # noqa: F401  (istehlakçıların qeydiyyatı)
    platform._dispatch(event_id)


@app.task(name="hp.write_audit", base=PlatformTask)
def write_audit(row):
    from bot import platform
    platform.write_audit(row)


@app.task(name="hp.archive_message", base=PlatformTask)
def archive_message(session_id, request_id, role, text):
    from bot import platform
    platform.archive_message(session_id, request_id, role, text)


@app.task(name="hp.analytics_rollup", base=PlatformTask)
def analytics_rollup():
    from bot import platform
    return platform.analytics_rollup()
