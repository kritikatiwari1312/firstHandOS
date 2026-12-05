"""Static scenario data: staff, facilities, clips, statements and the patient record.

Facility identity and coordinates come from an OpenStreetMap snapshot; their
operational status is simulated and labelled as such. Road ETA comes from a
cached OSRM route. Clips are served from the active incident's footage dir.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Optional

from . import config

_SCENARIO: dict = {}
CASE: dict = {}
USERS: dict = {}

_CLIP_ORDER = (
    "final.mp4",
    "main.mp4",
    "main-noisy.mp4",
    "alternate.mp4",
    "alternate-noisy.mp4",
    "unreadable.mp4",
    "unreadable-noisy.mp4",
    "street-normal.mp4",
)


def _load_scenario_file() -> dict:
    path = config.SCENARIO_FILE
    if not path.exists():
        legacy = config.SCENARIO_DIR / "scenario.json"
        path = legacy if legacy.exists() else path
    return json.loads(path.read_text(encoding="utf-8"))


def reload_scenario() -> None:
    """Reload CASE/USERS and clear caches after an incident switch."""
    global _SCENARIO, CASE, USERS
    for fn in (footage_manifest, _routes, audio_manifest, patient_bundle):
        cache_clear = getattr(fn, "cache_clear", None)
        if callable(cache_clear):
            cache_clear()
    _SCENARIO = _load_scenario_file()
    CASE = _SCENARIO
    USERS = {u["id"]: u for u in _SCENARIO.get("users", [])}


@lru_cache(maxsize=1)
def footage_manifest() -> dict:
    path = config.FOOTAGE_MANIFEST
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


@lru_cache(maxsize=1)
def _routes() -> dict:
    """Load routes for the active incident (config.ROUTES_FILE), with fallbacks."""
    candidates: list[Path] = []
    if config.ROUTES_FILE:
        candidates.append(Path(config.ROUTES_FILE))
    candidates.extend(
        [
            config.PROJECT_ROOT / "data" / "geo" / "routes-virginia-beach-osrm.json",
            config.PROJECT_ROOT / "data" / "geo" / "routes-goa-osrm.json",
            config.PROJECT_ROOT / "data" / "geo" / "routes-osrm.json",
        ]
    )
    seen: set[Path] = set()
    for path in candidates:
        path = path.resolve()
        if path in seen or not path.exists():
            continue
        seen.add(path)
        raw = json.loads(path.read_text(encoding="utf-8"))
        if raw.get("routes") and isinstance(raw["routes"], list) and raw["routes"] and raw["routes"][0].get("facility_id"):
            by_id = {r["facility_id"]: r for r in raw.get("routes", []) if r.get("facility_id")}
            return {"retrieved": raw.get("retrieved_at", ""), "by_id": by_id, "scene": raw.get("scene"), "format": "id"}
        if "routes" in raw and isinstance(raw.get("routes"), list):
            by_osm: dict[tuple, dict] = {}
            for route in raw.get("routes", []):
                by_osm[(route.get("osm_type"), route.get("osm_id"))] = route
            return {"retrieved": raw.get("retrieved_at", ""), "by_osm": by_osm, "scene": raw.get("scene"), "format": "geo"}
    path = config.SOURCES_DIR / "osrm-routes.json"
    if not path.exists():
        return {"routes": {}, "format": "legacy"}
    data = json.loads(path.read_text(encoding="utf-8"))
    data["format"] = "legacy"
    return data


def facilities() -> list[dict]:
    routes = _routes()
    out = []
    for f in _SCENARIO["facilities"]:
        item = dict(f)
        route = None
        if routes.get("format") == "id":
            route = routes.get("by_id", {}).get(f["id"])
        elif routes.get("format") == "geo":
            osm = f.get("osm") or {}
            route = routes.get("by_osm", {}).get((osm.get("type"), osm.get("id")))
        else:
            route = routes.get("routes", {}).get(f["id"])
        if route:
            geom = route.get("geometry") or {}
            coords = geom.get("coordinates") if isinstance(geom, dict) else geom
            item["route"] = {
                "duration_s": route["duration_s"],
                "distance_m": route["distance_m"],
                "eta_minutes": round(route["duration_s"] / 60, 1),
                "geometry": coords,
                "source": "OSRM demo server, cached " + str(routes.get("retrieved", "")) + " · estimated road ETA (no live traffic)",
            }
        out.append(item)
    return out


def facility(facility_id: str) -> Optional[dict]:
    return next((f for f in facilities() if f["id"] == facility_id), None)


def user(user_id: str) -> Optional[dict]:
    return USERS.get(user_id)


def handover_sheet_template() -> dict:
    return dict(_SCENARIO.get("handover_sheet") or {"sections": []})


# ---------------------------------------------------------------- clips
def _clip_files() -> dict[str, Path]:
    """Only clips in the active FOOTAGE_DIR (+ uploads)."""
    files: dict[str, Path] = {}
    root = config.FOOTAGE_DIR
    if root.exists():
        for p in sorted(root.glob("*.mp4")):
            if p.name == "veo-test-arrival.mp4":
                continue
            files[p.name] = p
    if config.UPLOADS_DIR.exists():
        for p in sorted(config.UPLOADS_DIR.glob("*.mp4")):
            if p.name == "veo-test-arrival.mp4":
                continue
            files[p.name] = p
    return files


def clip_names() -> list[str]:
    available = set(_clip_files())
    man = footage_manifest()
    if man.get("clips"):
        allowed = set(man["clips"].keys()) | set(man.get("playlist") or []) | set(man.get("negative_clips") or [])
        available &= allowed
    ordered = [n for n in _CLIP_ORDER if n in available]
    extras = sorted(available - set(ordered))
    return ordered + extras


def clip_path(name: str) -> Optional[Path]:
    return _clip_files().get(name)


def clip_manifest_entry(name: str) -> dict:
    man = footage_manifest()
    clips = man.get("clips") or {}
    entry = dict(clips.get(name) or {})
    if entry.get("inherits"):
        base = dict(clips.get(entry["inherits"]) or {})
        base.update({k: v for k, v in entry.items() if k != "inherits"})
        entry = base
    return entry


def clip_label(name: str) -> str:
    entry = clip_manifest_entry(name)
    if entry.get("label"):
        return entry["label"]
    return _SCENARIO.get("clip_labels", {}).get(name) or f"Upload · {Path(name).stem[:24]}"


def source_label_at(name: str, t: float) -> str | None:
    """Manifest-driven on-screen footage label for playback time t."""
    entry = clip_manifest_entry(name)
    segs = entry.get("source_segments") or []
    for seg in segs:
        if float(seg.get("start", 0)) <= float(t) < float(seg.get("end", 1e9)):
            return seg.get("label")
    if segs:
        return segs[-1].get("label")
    if entry.get("negative"):
        return "AI-generated"
    return None


def clips() -> list[dict]:
    out = []
    for name in clip_names():
        path = clip_path(name)
        uploaded = path is not None and path.parent == config.UPLOADS_DIR
        entry = clip_manifest_entry(name)
        noisy = "-noisy" in name or bool(entry.get("noisy"))
        negative = name == "street-normal.mp4" or name in (_SCENARIO.get("negative_clips") or []) or bool(entry.get("negative"))
        out.append({
            "name": name,
            "label": clip_label(name),
            "simulated": entry.get("simulated", True),
            "ai_generated": bool(entry.get("ai_generated")),
            "uploaded": uploaded,
            "noisy": noisy,
            "negative": negative,
            "monitor_overlay": bool(entry.get("monitor_overlay", footage_manifest().get("monitor_overlay", False))),
            "monitor_window": entry.get("monitor_window"),
            "crew_audio_window": entry.get("crew_audio_window"),
            "crew_audio_windows": entry.get("crew_audio_windows"),
            "dialogue": entry.get("dialogue") or [],
            "source_segments": entry.get("source_segments") or [],
            "chapters": entry.get("chapters") or [],
            "auto_snapshots": entry.get("auto_snapshots") or [],
            "witness_window": entry.get("witness_window"),
            "url": f"/media/footage/{name}",
            "poster": None,
        })
    return out


def playlist() -> list[str]:
    man = footage_manifest()
    wanted = list(man.get("playlist") or _SCENARIO.get("playlist") or [])
    available = set(clip_names())
    return [n for n in wanted if n in available] or [n for n in clip_names() if n in {"final.mp4", "main.mp4"}][:1] or clip_names()[:1]


def default_clip() -> str:
    names = playlist() or clip_names()
    for preferred in ("final.mp4", "main.mp4"):
        if preferred in names:
            return preferred
    return names[0] if names else "main.mp4"


def footage_variants() -> list[dict]:
    return clips()


def duration_seconds() -> float:
    man = footage_manifest()
    if man.get("duration_seconds"):
        return float(man["duration_seconds"])
    return float(_SCENARIO.get("duration_seconds") or 40)


# ---------------------------------------------------------------- audio
@lru_cache(maxsize=1)
def audio_manifest() -> dict:
    path = config.AUDIO_DIR / "manifest.json"
    if not path.exists():
        return {"statements": [], "utterances": []}
    return json.loads(path.read_text(encoding="utf-8"))


def statements() -> list[dict]:
    """Statement sources. The reference script is never exposed to the pipeline."""
    out = []
    for st in audio_manifest().get("statements", []):
        out.append({
            "id": st["id"], "speaker": st["speaker"], "speaker_role": st["speaker_role"],
            "captured_at": st["captured_at"], "file": st["file"], "path": str(config.AUDIO_DIR / st["file"]),
            "synthetic": True,
        })
    if config.UPLOADS_DIR.exists():
        for meta in sorted(config.UPLOADS_DIR.glob("*.statement.json")):
            out.append(json.loads(meta.read_text(encoding="utf-8")))
    return out


def statement(statement_id: str) -> Optional[dict]:
    return next((s for s in statements() if s["id"] == statement_id), None)


def utterances() -> list[dict]:
    return [
        {
            "id": u["id"],
            "label": u["label"],
            "file": u["file"],
            "url": f"/media/audio/{u['file']}",
            "synthetic": True,
            "reference_script": u.get("reference_script"),
        }
        for u in audio_manifest().get("utterances", [])
    ]


def utterance_path(utterance_id: str) -> Optional[Path]:
    for u in audio_manifest().get("utterances", []):
        if u["id"] == utterance_id:
            return config.AUDIO_DIR / u["file"]
    return None


# ---------------------------------------------------------------- patient
@lru_cache(maxsize=1)
def patient_bundle() -> dict:
    path = config.SCENARIO_DIR / "patient-fhir.json"
    if not path.exists():
        return {"resourceType": "Bundle", "entry": []}
    return json.loads(path.read_text(encoding="utf-8"))


def reset_caches() -> None:
    reload_scenario()


# Initial load (after cached helpers exist)
reload_scenario()
