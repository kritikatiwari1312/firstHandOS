"""Multi-incident registry. Switching reloads scenario + footage + routes — no per-case branches."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from . import config

_ACTIVE_FILE = "active_incident.txt"


def _index_path() -> Path:
    return config.PROJECT_ROOT / "data" / "incidents" / "index.json"


def load_index() -> dict:
    path = _index_path()
    if not path.exists():
        return {"default": "vb-stroke", "incidents": []}
    return json.loads(path.read_text(encoding="utf-8"))


def list_incidents() -> list[dict]:
    return list(load_index().get("incidents") or [])


def get_incident(incident_id: str | None = None) -> Optional[dict]:
    idx = load_index()
    wanted = incident_id or active_id() or idx.get("default")
    for item in idx.get("incidents") or []:
        if item.get("id") == wanted:
            return dict(item)
    items = idx.get("incidents") or []
    return dict(items[0]) if items else None


def active_id() -> str:
    path = config.DATA_DIR / _ACTIVE_FILE
    if path.exists():
        val = path.read_text(encoding="utf-8").strip()
        if val:
            return val
    return str(load_index().get("default") or "vb-stroke")


def _resolve(rel: str) -> Path:
    p = Path(rel)
    if not p.is_absolute():
        p = config.PROJECT_ROOT / p
    return p.resolve()


def apply_incident(incident_id: str | None = None) -> dict:
    """Point config at this incident's scenario, footage, and routes. Clears scenario caches."""
    item = get_incident(incident_id)
    if not item:
        raise ValueError(f"Unknown incident: {incident_id}")

    config.ACTIVE_INCIDENT_ID = item["id"]
    config.SCENARIO_FILE = _resolve(item["scenario"])
    config.FOOTAGE_DIR = _resolve(item["footage_dir"])
    config.FOOTAGE_MANIFEST = config.FOOTAGE_DIR / "manifest.json"
    config.ROUTES_FILE = _resolve(item["routes"]) if item.get("routes") else None
    config.INCIDENT_INSTRUCTION_KEY = item.get("instruction") or "stroke"

    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    (config.DATA_DIR / _ACTIVE_FILE).write_text(item["id"], encoding="utf-8")

    from . import scenario as scenario_mod

    scenario_mod.reload_scenario()
    return item


def ensure_active() -> dict:
    return apply_incident(active_id())
