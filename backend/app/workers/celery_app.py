"""Celery application + beat schedule (P2-5, 04_TRD §2, §6).

Celery owns distributed execution (running tasks, retries, scheduling); the job
aggregation pipeline is a scheduled beat job that populates the global `jobs`
table upstream of the agent graph (it is infrastructure, not a graph node).
"""

from celery import Celery

from app.config import settings

celery_app = Celery(
    "gigpilot",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_acks_late=True,  # redeliver if a worker dies mid-task (§6)
    task_reject_on_worker_lost=True,
    task_time_limit=600,
    task_soft_time_limit=540,
    worker_max_tasks_per_child=200,
    timezone="UTC",
    broker_connection_retry_on_startup=True,
    beat_schedule={
        "aggregate-jobs-every-30-min": {
            "task": "app.workers.tasks.aggregate_jobs",
            "schedule": 1800.0,
        },
    },
)
