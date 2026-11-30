"""Authenticated submission and polling of asynchronous summary reports."""
import secrets

from fastapi import APIRouter, Depends, HTTPException
from kombu.exceptions import OperationalError
from pydantic import BaseModel
from redis.exceptions import RedisError

from app.config import settings
from app.deps import CurrentUser
from app.rate_limit import limit_auth
from app.task_summary import TaskSummary
from app.worker import celery, generate_summary

router = APIRouter(prefix="/reports/task-summary", tags=["reports"])


class ReportAccepted(BaseModel):
    job_id: str


class ReportStatus(BaseModel):
    state: str
    summary: TaskSummary | None = None


def _require_worker() -> None:
    if not settings.redis_url:
        raise HTTPException(status_code=503, detail="Report queue unavailable")


@router.post("", status_code=202, response_model=ReportAccepted, dependencies=[Depends(limit_auth)])
def submit_report(user: CurrentUser):
    _require_worker()
    job_id = secrets.token_hex(16)
    try:
        generate_summary.apply_async(args=[user.id], task_id=f"{user.id}-{job_id}", expires=120, retry=False)
    except (OperationalError, RedisError) as exc:
        raise HTTPException(status_code=503, detail="Report queue unavailable") from exc
    return ReportAccepted(job_id=job_id)


@router.get("/{job_id}", response_model=ReportStatus)
def report_status(job_id: str, user: CurrentUser):
    _require_worker()
    if len(job_id) != 32 or any(character not in "0123456789abcdef" for character in job_id):
        raise HTTPException(status_code=404, detail="Report unavailable")
    try:
        result = celery.AsyncResult(f"{user.id}-{job_id}")
        state = result.state
        if state == "SUCCESS":
            return ReportStatus(state="ready", summary=result.result)
    except (OperationalError, RedisError) as exc:
        raise HTTPException(status_code=503, detail="Report queue unavailable") from exc
    if state in {"FAILURE", "REVOKED"}:
        return ReportStatus(state="failed")
    return ReportStatus(state="pending_or_expired")
