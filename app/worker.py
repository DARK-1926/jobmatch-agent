"""Celery worker + beat schedule for the periodic index refresh."""
from celery import Celery

from app.config import get_settings

s = get_settings()
celery = Celery("jobmatch", broker=s.redis_url, backend=s.redis_url)
celery.conf.beat_schedule = {
    "refresh-jobs": {"task": "app.worker.refresh", "schedule": s.refresh_minutes * 60.0},
}
celery.conf.timezone = "UTC"


@celery.task(name="app.worker.refresh")
def refresh() -> dict:  # type: ignore[type-arg]
    from app.ingest.pipeline import ingest_all

    return ingest_all()
