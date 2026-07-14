"""Append-only usage log. One row per billable request."""
import csv
import hashlib
import os
import threading
from datetime import datetime, timezone

_PATH = os.environ.get("USAGE_PATH", "usage.csv")
_LOCK = threading.Lock()
_FIELDS = ["ts", "endpoint", "video_id_hash", "status", "paid", "revenue_usd", "payer_addr"]


def log(endpoint: str, video_id: str, status: int, paid: bool,
        revenue_usd: float, payer_addr: str = ""):
    row = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "endpoint": endpoint,
        "video_id_hash": hashlib.sha256(video_id.encode()).hexdigest()[:12] if video_id else "",
        "status": status,
        "paid": int(paid),
        "revenue_usd": f"{revenue_usd:.4f}",
        "payer_addr": payer_addr,
    }
    with _LOCK:
        new = not os.path.exists(_PATH)
        with open(_PATH, "a", newline="") as f:
            w = csv.DictWriter(f, fieldnames=_FIELDS)
            if new:
                w.writeheader()
            w.writerow(row)
