"""MongoDB connection and repository helpers."""
from __future__ import annotations
import os
from datetime import datetime, timezone
from typing import Any
from dotenv import load_dotenv
from pymongo import DESCENDING, MongoClient
from pymongo.collection import Collection
from pymongo.database import Database
from pymongo.errors import AutoReconnect, NotPrimaryError, ServerSelectionTimeoutError
from pymongo.read_preferences import ReadPreference
from pymongo.write_concern import WriteConcern

load_dotenv()
MONGO_URI = os.getenv("MONGO_URI", "")
MONGO_DB = os.getenv("MONGO_DB", "appdb")
WRITE_CONCERN = os.getenv("WRITE_CONCERN", "majority")
READ_PREFERENCE = os.getenv("READ_PREFERENCE", "primary").lower()
SERVER_SELECTION_TIMEOUT_MS = int(os.getenv("SERVER_SELECTION_TIMEOUT_MS", "15000"))
_client: MongoClient[dict[str, Any]] | None = None

def _read_preference() -> ReadPreference:
    preferences = {"primary": ReadPreference.PRIMARY, "primarypreferred": ReadPreference.PRIMARY_PREFERRED, "secondary": ReadPreference.SECONDARY, "secondarypreferred": ReadPreference.SECONDARY_PREFERRED, "nearest": ReadPreference.NEAREST}
    try:
        return preferences[READ_PREFERENCE]
    except KeyError as exc:
        raise ValueError(f"Unsupported READ_PREFERENCE: {READ_PREFERENCE}") from exc

def get_client() -> MongoClient[dict[str, Any]]:
    if _client is None:
        raise RuntimeError("MongoDB client is not initialized")
    return _client

def get_database() -> Database[dict[str, Any]]:
    return get_client()[MONGO_DB]

def get_notes() -> Collection[dict[str, Any]]:
    concern: int | str = int(WRITE_CONCERN) if WRITE_CONCERN == "1" else "majority"
    return get_database().get_collection("notes", write_concern=WriteConcern(w=concern))

def set_write_concern(value: str) -> None:
    global WRITE_CONCERN
    if value not in {"1", "majority"}:
        raise ValueError("WRITE_CONCERN must be '1' or 'majority'")
    WRITE_CONCERN = value

def start_client() -> MongoClient[dict[str, Any]]:
    global _client
    if not MONGO_URI:
        raise RuntimeError("MONGO_URI is required")
    _client = MongoClient(MONGO_URI, read_preference=_read_preference(), retryWrites=True, serverSelectionTimeoutMS=SERVER_SELECTION_TIMEOUT_MS)
    _client.admin.command("ping")
    get_notes().create_index([("created_at", DESCENDING)])
    return _client

def stop_client() -> None:
    global _client
    if _client is not None:
        _client.close()
        _client = None

def utc_now() -> datetime:
    return datetime.now(timezone.utc)

def mongo_connection_errors() -> tuple[type[Exception], ...]:
    return (ServerSelectionTimeoutError, AutoReconnect, NotPrimaryError)

def current_primary() -> str | None:
    return get_client().admin.command("hello").get("primary")

