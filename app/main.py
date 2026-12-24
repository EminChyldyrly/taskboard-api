from pathlib import Path

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import FileResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.deps import DbSession
from app.telemetry import observe_request

from app.routers import auth, comments, reports, tasks

app = FastAPI(title="taskboard-api", version="0.1.0", description="API трекера задач: авторы, исполнители, комментарии")
app.middleware("http")(observe_request)
app.include_router(auth.router)
app.include_router(tasks.router)
app.include_router(comments.router)
app.include_router(reports.router)


@app.get("/health", tags=["service"])
def health():
    return {"status": "ok"}


@app.get("/ready", tags=["service"])
def ready(db: DbSession):
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    return {"status": "ok"}


@app.get("/metrics", include_in_schema=False)
def metrics():
    return Response(generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})

@app.get("/demo", include_in_schema=False)
def demo():
    """A same-origin browser client; no mocks, embedded secrets or shared identity."""
    return FileResponse(Path(__file__).parent / "static" / "demo.html", media_type="text/html",
                        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                                 "Referrer-Policy": "no-referrer"})
