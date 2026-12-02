import json
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.analyst import Analyst, chat_from_environment
from app.db import Store
from app.ingest import MEDIA, ROOT, Replay
from app.models import utc
from app.perception import vision_from_environment

STATIC = ROOT / "app" / "static"
Limit = Annotated[int, Query(ge=1, le=200)]
Offset = Annotated[int, Query(ge=0, le=1_000_000)]
Name = Annotated[str | None, Query(min_length=1, max_length=100)]
RowId = Annotated[int | None, Query(gt=0, le=2**63 - 1)]


class ReplayRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fixture_id: str = Field(min_length=1, max_length=100)
    speed: float = Field(default=10, ge=1, le=100, allow_inf_nan=False)


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=1, max_length=500)
    mission_id: str | None = Field(default=None, max_length=100)
    context: dict[str, Any] | None = Field(default=None, max_length=10)


def _timestamp(value):
    if value is None:
        return None
    try:
        return utc(value)
    except ValueError as exc:
        raise HTTPException(422, "Use an ISO 8601 timestamp with a UTC offset") from exc


def create_app(db_path=None, *, media=MEDIA, adapter=None, chat_model=None):
    default_db = os.environ.get("SENTINELIQ_DB", str(ROOT / "data" / "patrols.sqlite"))
    store = Store(db_path if db_path is not None else default_db)
    replay = Replay(store, media=Path(media), adapter=adapter)
    analyst = Analyst(store, chat_model=chat_model)

    @asynccontextmanager
    async def lifespan(_):
        yield
        replay.close()

    app = FastAPI(title="SentinelIQ Patrol Console", version="0.1.0", lifespan=lifespan,
                  docs_url=None, redoc_url=None)
    app.state.store = store
    app.state.replay = replay
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.get("/", include_in_schema=False)
    def dashboard():
        return FileResponse(STATIC / "index.html")

    @app.get("/api/fixtures")
    def fixtures():
        return replay.fixtures()

    @app.get("/api/missions")
    def missions():
        return store.missions()

    @app.post("/api/replay/start", status_code=202)
    def start(request: ReplayRequest):
        try:
            return replay.start(request.fixture_id, request.speed)
        except KeyError as exc:
            raise HTTPException(404, "Unknown or unavailable replay source") from exc
        except RuntimeError as exc:
            raise HTTPException(409, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc

    @app.get("/api/replay/status")
    def status():
        return replay.status()

    @app.post("/api/replay/stop")
    def stop():
        return replay.stop()

    @app.get("/api/media/drone-park")
    def video():
        if not replay.media.is_file():
            raise HTTPException(404, "The local attributed clip is unavailable")
        return FileResponse(replay.media, media_type="video/webm")

    @app.get("/api/frames")
    def frames(mission_id: Name = None, zone: Name = None, category: Name = None,
               start_utc: Name = None, end_utc: Name = None,
               frame_id: RowId = None, evidence_id: RowId = None,
               limit: Limit = 50, offset: Offset = 0):
        start, end = _timestamp(start_utc), _timestamp(end_utc)
        if start and end and start > end:
            raise HTTPException(422, "Start must be at or before end")
        return store.frames(mission_id=mission_id, zone=zone, category=category,
                            start_utc=start, end_utc=end, frame_id=frame_id,
                            evidence_id=evidence_id, limit=limit, offset=offset)

    @app.get("/api/events")
    def events(mission_id: Name = None, zone: Name = None, category: Name = None,
               event_id: RowId = None, start_utc: Name = None, end_utc: Name = None,
               limit: Limit = 50, offset: Offset = 0):
        start, end = _timestamp(start_utc), _timestamp(end_utc)
        if start and end and start > end:
            raise HTTPException(422, "Start must be at or before end")
        return store.events(mission_id=mission_id, zone=zone, category=category,
                            event_id=event_id, start_utc=start, end_utc=end, limit=limit, offset=offset)

    @app.get("/api/alerts")
    def alerts(mission_id: Name = None, limit: Limit = 50, offset: Offset = 0):
        return store.alerts(mission_id=mission_id, limit=limit, offset=offset)

    @app.get("/api/zones")
    def zones(zone: Name = None, category: Name = None, as_of: Name = None):
        return store.zones(zone=zone, category=category, as_of=_timestamp(as_of))

    @app.get("/api/summary")
    def summary(mission_id: Name = None):
        return store.summary(mission_id=mission_id)

    @app.post("/api/ask")
    def ask(request: Question):
        if not request.question.strip():
            raise HTTPException(422, "Question must contain text")
        try:
            return analyst.ask(request.question, mission_id=request.mission_id, context=request.context)
        except ValidationError as exc:
            raise HTTPException(422, "Invalid analyst mission or follow-up context") from exc

    @app.get("/api/benchmarks")
    def benchmarks():
        path = ROOT / "artifacts" / "benchmark.json"
        if not path.is_file():
            return {"status": "NOT RUN"}
        return json.loads(path.read_text(encoding="utf-8"))

    return app


def from_environment():
    return create_app(adapter=vision_from_environment(), chat_model=chat_from_environment())
