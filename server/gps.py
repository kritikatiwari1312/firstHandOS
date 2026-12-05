"""Latest position reported by the unit's phone. Held in memory: only the current fix matters."""
from __future__ import annotations

import time

from .cases import CASE
from .errors import CaseError

_FIX: dict = {}


def report(body: dict) -> dict:
    try:
        lat, lon = float(body["lat"]), float(body["lon"])
        accuracy = float(body.get("accuracy") or 0)
    except (KeyError, TypeError, ValueError):
        raise CaseError(422, "invalid_fix", "Send lat and lon as numbers.")
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise CaseError(422, "invalid_fix", "Position is out of range.")
    _FIX.setdefault(CASE.get(), {}).update(lat=lat, lon=lon, accuracy=accuracy, at=time.time())
    return {"ok": True}


def latest() -> dict:
    fix = _FIX.get(CASE.get())
    if not fix:
        return {"fix": None}
    age = time.time() - fix["at"]
    return {"fix": {**fix, "age_seconds": round(age, 1)} if age < 30 else None}
