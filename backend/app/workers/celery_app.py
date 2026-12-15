"""Celery application + beat schedule (P2-5, 04_TRD §2, §6).

Celery owns distributed execution (running tasks, retries, scheduling); the job
aggregation pipeline is a scheduled beat job that populates the global `jobs`
table upstream of the agent graph (it is infrastructure, not a graph node).
"""

import logging
import ssl

from celery import Celery
from celery.signals import worker_ready

from app.config import settings

log = logging.getLogger(__name__)

_broker_url = settings.redis_url

_broker_transport_options: dict = {}
_broker_use_ssl = None

if _broker_url.startswith("rediss://"):
    _broker_use_ssl = {"ssl_cert_reqs": ssl.CERT_REQUIRED}

celery_app = Celery(
    "gigpilot",
    broker=_broker_url,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    # No result backend — we never call AsyncResult; saves Upstash commands.
    result_backend=None,
    task_ignore_result=True,
    task_store_errors_even_if_ignored=False,
    task_acks_late=True,  # redeliver if a worker dies mid-task (§6)
    task_reject_on_worker_lost=True,
    task_time_limit=600,
    task_soft_time_limit=540,
    worker_max_tasks_per_child=200,
    timezone="UTC",
    broker_connection_retry_on_startup=True,
    # TLS for Upstash rediss:// URLs
    broker_use_ssl=_broker_use_ssl,
    # Cut idle Redis polling to stay under Upstash free 500K cmds/month.
    broker_transport_options={
        "visibility_timeout": 3600,
        "queue_order_strategy": "sorted",
        **_broker_transport_options,
    },
    # Worker polls the broker every 5s instead of default 1s.
    worker_prefetch_multiplier=1,
    beat_schedule={
        "aggregate-jobs-every-30-min": {
            "task": "app.workers.tasks.aggregate_jobs",
            "schedule": 1800.0,
        },
    },
)

_STARTUP_LOCK_KEY = "gigpilot:aggregate_startup_lock"
_STARTUP_LOCK_TTL = 600  # 10 minutes — prevents duplicate runs on rapid restarts


@worker_ready.connect
def _enqueue_aggregation_on_startup(**_kwargs):
    """Fire aggregate_jobs once when the worker boots so the feed isn't empty.

    A Redis SET NX lock (10 min expiry) guards against rapid container
    restarts piling up duplicate runs. The 30-min beat schedule continues
    independently.
    """
    try:
        from redis import Redis

        kw = {}
        if _broker_url.startswith("rediss://"):
            kw["ssl_cert_reqs"] = ssl.CERT_REQUIRED
        r = Redis.from_url(settings.redis_url, **kw)
        acquired = r.set(_STARTUP_LOCK_KEY, "1", nx=True, ex=_STARTUP_LOCK_TTL)
        r.close()
        if not acquired:
            log.info("Startup aggregation skipped — lock held (recent restart)")
            return
    except Exception:  # noqa: BLE001
        pass  # Redis down → run anyway (fail-open)

    celery_app.send_task("app.workers.tasks.aggregate_jobs")
    log.info("Startup aggregation enqueued")
