"""Caps on model calls, so a shared link cannot drain the quota. One instance, so memory is enough."""
from __future__ import annotations

import os
import time
from collections import defaultdict, deque

# path -> calls allowed per visitor per hour
PER_VISITOR = {"/api/ask": 20, "/api/live/command": 60, "/api/live/insight": 60, "/api/agent/run": 10, "/api/stt": 30,
               "/api/unit/confirm-activation": 30, "/api/snapshots": 80}
DAILY = int(os.getenv("DAILY_CALL_CAP", "1500"))
STARTS_PER_ADDRESS = 30
_hits: dict[tuple, deque] = defaultdict(deque)


def take(key: tuple, limit: int, window: float) -> bool:
    now = time.time()
    seen = _hits[key]
    while seen and now - seen[0] > window:
        seen.popleft()
    if len(seen) >= limit:
        return False
    seen.append(now)
    return True


def allow(path: str, visitor: str) -> bool:
    limit = PER_VISITOR.get(path)
    if limit is None or not visitor:
        return True
    return take((visitor, path), limit, 3600) and take(("all",), DAILY, 86400)
