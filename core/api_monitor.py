"""In-session API telemetry: response times, errors, pagination and quota snapshots."""
from __future__ import annotations

import time
from collections import Counter, deque
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class RequestRecord:
    ts: float
    path: str
    status: int | None
    elapsed_ms: int
    error: str | None = None


@dataclass
class ApiMonitor:
    history_size: int = 200
    records: deque = field(default_factory=lambda: deque(maxlen=200))
    errors: deque = field(default_factory=lambda: deque(maxlen=50))
    status_counts: Counter = field(default_factory=Counter)
    pages_fetched: int = 0
    last_pagination: dict[str, Any] = field(default_factory=dict)
    total_requests: int = 0

    def record(self, path: str, status: int | None, elapsed_ms: int, error: str | None = None) -> None:
        rec = RequestRecord(time.time(), path, status, elapsed_ms, error)
        self.records.append(rec)
        self.total_requests += 1
        self.status_counts[status if status is not None else "network"] += 1
        if error or (status is not None and status >= 400):
            self.errors.append(rec)

    def record_page(self, path: str, page: int, items: int, has_next: bool) -> None:
        self.pages_fetched += 1
        self.last_pagination = {"path": path, "page": page, "items": items, "has_next": has_next}

    # ------------------------------------------------------------ summaries
    def latency_stats(self) -> dict[str, int]:
        times = sorted(r.elapsed_ms for r in self.records if r.status is not None)
        if not times:
            return {"count": 0, "avg": 0, "min": 0, "max": 0, "p95": 0, "last": 0}
        p95 = times[min(len(times) - 1, int(round(0.95 * (len(times) - 1))))]
        return {"count": len(times), "avg": int(sum(times) / len(times)), "min": times[0], "max": times[-1],
                "p95": p95, "last": self.records[-1].elapsed_ms}

    def error_rate(self) -> float:
        return (len([r for r in self.records if r.error or (r.status or 0) >= 400]) / len(self.records) * 100
                if self.records else 0.0)

    def recent_errors(self, n: int = 10) -> list[dict[str, Any]]:
        return [{"time": datetime.fromtimestamp(r.ts).strftime("%H:%M:%S"), "path": r.path,
                 "status": r.status if r.status is not None else "—", "error": r.error or ""}
                for r in list(self.errors)[-n:][::-1]]
