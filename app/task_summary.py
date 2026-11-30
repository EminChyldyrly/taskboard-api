"""Short-lived per-user task counts for the dashboard."""

from pydantic import BaseModel, ValidationError
from redis.exceptions import RedisError
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import Task
from app.rate_limit import redis_client


class TaskSummary(BaseModel):
    todo: int = 0
    in_progress: int = 0
    done: int = 0


def task_summary(db: Session, user_id: int, *, fresh: bool = False) -> TaskSummary:
    key = f"taskboard:summary:v1:{user_id}"
    if redis_client is not None and not fresh:
        try:
            cached = redis_client.get(key)
            if cached is not None:
                return TaskSummary.model_validate_json(cached)
        except (RedisError, ValidationError):
            pass

    rows = db.execute(
        select(Task.status, func.count())
        .where(or_(Task.author_id == user_id, Task.assignee_id == user_id))
        .group_by(Task.status)
    )
    summary = TaskSummary(**dict(rows.all()))
    if redis_client is not None:
        try:
            redis_client.set(key, summary.model_dump_json(), ex=15)
        except RedisError:
            pass
    return summary
