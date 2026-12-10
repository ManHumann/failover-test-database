"""Write a note every 200 ms and summarize failover behavior on Ctrl+C."""
from __future__ import annotations
import os
import time
from datetime import datetime, timezone
from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import PyMongoError

load_dotenv()
uri = os.environ["MONGO_URI"]
db_name = os.getenv("MONGO_DB", "appdb")
client = MongoClient(uri, retryWrites=True, serverSelectionTimeoutMS=int(os.getenv("SERVER_SELECTION_TIMEOUT_MS", "15000")))
notes = client[db_name].get_collection("notes")
successful_times: list[float] = []
total = failures = 0

def primary() -> str:
    try:
        return client.admin.command("hello").get("primary") or "none"
    except PyMongoError:
        return "unknown"

try:
    print("timestamp result latency_ms primary")
    while True:
        started = time.perf_counter(); stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        total += 1
        try:
            notes.insert_one({"text": f"cli-{total}", "created_at": datetime.now(timezone.utc), "written_by": primary()})
            successful_times.append(time.time()); result = "success"
        except PyMongoError as exc:
            failures += 1; result = f"failure:{str(exc).splitlines()[0][:80]}"
        print(f"{stamp} {result} {(time.perf_counter()-started)*1000:.1f} {primary()}", flush=True)
        time.sleep(.2)
except KeyboardInterrupt:
    gaps = [b - a for a, b in zip(successful_times, successful_times[1:])]
    longest = max(gaps, default=0)
    print(f"\nSummary: total writes={total}, failures={failures}, longest gap between successful writes={longest:.2f}s")
    for a, b in zip(successful_times, successful_times[1:]):
        if b - a > 2:
            print(f"Gap over 2s: {datetime.fromtimestamp(a, timezone.utc).isoformat()} -> {datetime.fromtimestamp(b, timezone.utc).isoformat()} ({b-a:.2f}s)")
finally:
    client.close()
