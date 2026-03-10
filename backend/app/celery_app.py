from celery import Celery
from kombu import Queue

from app.config import get_settings


settings = get_settings()

celery_app = Celery(
    "time_series_system",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["app.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    worker_prefetch_multiplier=1,
    task_default_queue="default",
    task_queues=(
        Queue("default"),
        Queue(settings.celery_preprocess_queue),
        Queue(settings.celery_training_queue),
        Queue(settings.celery_prediction_queue),
    ),
    task_routes={
        "app.tasks.preprocess_dataset": {"queue": settings.celery_preprocess_queue},
        "app.tasks.train_model": {"queue": settings.celery_training_queue},
        "app.tasks.batch_predict": {"queue": settings.celery_prediction_queue},
    },
)
