from __future__ import annotations
import logging
import socket
import time
from pathlib import Path
from contextlib import asynccontextmanager
from typing import Any
from bson import ObjectId
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from dotenv import set_key
from . import db

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(_: FastAPI):
    db.start_client()
    yield
    db.stop_client()

app = FastAPI(title="MongoDB Replica Set Demo", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"), name="static")

class NoteCreate(BaseModel):
    text: str = Field(min_length=1, max_length=280)

class WriteConcernUpdate(BaseModel):
    value: str = Field(pattern="^(1|majority)$")

def serialize_note(note: dict[str, Any]) -> dict[str, Any]:
    return {"id": str(note["_id"]), "text": note["text"], "created_at": note["created_at"].isoformat(), "written_by": note.get("written_by")}

@app.middleware("http")
async def request_logging(request: Request, call_next):
    started = time.perf_counter(); error: str | None = None
    try:
        return await call_next(request)
    except Exception as exc:
        error = str(exc)
        raise
    finally:
        logger.info("operation=%s duration_ms=%.1f error=%s", request.url.path, (time.perf_counter() - started) * 1000, error or "none")

def mongo_unavailable(exc: Exception) -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": str(exc).splitlines()[0][:200]})

@app.get("/")
async def index() -> FileResponse:
    return FileResponse("static/index.html")

@app.get("/api/notes")
async def list_notes() -> list[dict[str, Any]]:
    try:
        return [serialize_note(note) for note in db.get_notes().find().sort("created_at", -1).limit(50)]
    except db.mongo_connection_errors() as exc:
        raise HTTPException(503, str(exc).splitlines()[0][:200]) from exc

@app.post("/api/notes", status_code=201)
async def create_note(payload: NoteCreate) -> dict[str, Any]:
    try:
        primary = db.current_primary()
        note = {"text": payload.text, "created_at": db.utc_now(), "written_by": primary or socket.gethostname()}
        result = db.get_notes().insert_one(note)
        note["_id"] = result.inserted_id
        return serialize_note(note)
    except db.mongo_connection_errors() as exc:
        raise HTTPException(503, "Database unavailable during write") from exc

@app.delete("/api/notes/{note_id}")
async def delete_note(note_id: str) -> dict[str, bool]:
    if not ObjectId.is_valid(note_id):
        raise HTTPException(400, "Invalid note id")
    try:
        result = db.get_notes().delete_one({"_id": ObjectId(note_id)})
        if result.deleted_count == 0:
            raise HTTPException(404, "Note not found")
        return {"deleted": True}
    except db.mongo_connection_errors() as exc:
        raise HTTPException(503, "Database unavailable during delete") from exc

@app.get("/api/cluster")
async def cluster_info() -> dict[str, Any]:
    started = time.perf_counter()
    try:
        hello = db.get_client().admin.command("hello")
        return {"set_name": hello.get("setName"), "primary": hello.get("primary"), "hosts": hello.get("hosts", []), "me": hello.get("me"), "secondary": hello.get("secondary", False), "round_trip_ms": round((time.perf_counter() - started) * 1000, 1)}
    except db.mongo_connection_errors() as exc:
        raise HTTPException(503, "No primary / unreachable") from exc

@app.get("/api/write-concern")
async def write_concern_info() -> dict[str, str]:
    return {"value": db.WRITE_CONCERN}

@app.put("/api/write-concern")
async def update_write_concern(payload: WriteConcernUpdate) -> dict[str, str]:
    env_file = Path(__file__).resolve().parent.parent / ".env"
    try:
        set_key(str(env_file), "WRITE_CONCERN", payload.value)
    except OSError as exc:
        raise HTTPException(500, "Could not save write concern to .env") from exc
    db.set_write_concern(payload.value)
    return {"value": db.WRITE_CONCERN}

@app.get("/api/health", response_model=None)
async def health() -> dict[str, str] | JSONResponse:
    try:
        db.get_client().admin.command("ping")
        return {"status": "ok"}
    except db.mongo_connection_errors() as exc:
        return mongo_unavailable(exc)

