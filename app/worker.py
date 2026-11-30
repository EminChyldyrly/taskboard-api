"""Generate task summaries in a separate Celery worker."""
from celery import Celery

from app.config import settings
from app.database import SessionLocal
from app.task_summary import task_summary

celery = Celery("taskboard", broker=settings.redis_url, backend=settings.redis_url)
celery.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    result_expires=300,
    task_time_limit=30,
    task_acks_late=True,
    broker_connection_retry_on_startup=True,
    broker_transport_options={"socket_timeout": 1, "socket_connect_timeout": 1},
    redis_socket_timeout=1,
    redis_socket_connect_timeout=1,
)


@celery.task
def generate_summary(user_id: int) -> dict:
    with SessionLocal() as db:
        return task_summary(db, user_id, fresh=True).model_dump()
