"""Incident record and its rules.

One SQLite row holds the incident as JSON; every mutation runs inside
BEGIN IMMEDIATE so the responder, dispatch and hospital sessions see one
consistent record. This is a single-process lock, not a distributed commit.

Rules enforced here (tests in tests/test_store.py):
- Only approved evidence enters a handover draft; unknowns stay unknown.
- A draft is an immutable snapshot. Publishing commits that exact version and
  only while it is the latest prepared draft. Older approvals are rejected.
- Retries with the same idempotency key return the original result.
- A human chooses the destination. No draft without one.
- Each publish sends an alert for that version to the destination. Older
  pending alerts are superseded. An acknowledgment names one version; a late
  acknowledgment of an older version leaves the latest one pending.
- An alert left unanswered past the timeout opens a dispatch follow-up.
- Bay readiness is a separate nurse task, not part of acknowledgment.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from . import cloud
from . import cases, config, scenario
from .errors import CaseError

MAX_ACTIVITY = 160
MAX_ACCESS = 300


def now_iso(offset: float = 0.0) -> str:
    return (datetime.now(timezone.utc) + timedelta(seconds=offset)).isoformat(timespec="milliseconds")


def parse_iso(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _short_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:6]}"


def fresh_state() -> dict:
    opened = now_iso()
    return {
        "case_id": scenario.CASE["case_id"],
        "session": uuid.uuid4().hex[:8],
        "opened_at": opened,
        "clock_offset": 0.0,
        "clip": scenario.default_clip(),
        "playlist": scenario.playlist(),
        "evidence": [],
        "snapshots": [],
        "facts": [],
        "facts_meta": None,
        "destination": None,
        "versions": [],
        "published_version": None,
        "alerts": [],
        "ack_attempts": [],
        "followups": [],
        "bay_task": None,
        "access_log": [],
        "activity": [],
        "captions": [],
        "costs": [],
        "metrics": {
            "first_publish_at": None,
            "first_ack_latest_at": None,
            "bay_ready_at": None,
            "voice_turns": 0,
            "manual_actions": 0,
        },
        "idempotency": {},
        "ui": {"panel": "evidence", "reason": None, "at": opened, "focus": None},
        "index_status": {},
        "unit": {
            "state": "standby",
            "reason": None,
            "confidence": None,
            "activated_at": None,
            "pre_roll_retained": False,
            "recording": False,
        },
        "simulation_notice": scenario.CASE.get("simulation_notice"),
        "patient_label": scenario.CASE.get("patient_label"),
    }


class CaseStore:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("CREATE TABLE IF NOT EXISTS incident (id INTEGER PRIMARY KEY CHECK (id = 1), body TEXT NOT NULL, revision INTEGER NOT NULL)")
        self.revision = 0
        with self._lock:
            try:
                row = self._conn.execute("SELECT revision FROM incident WHERE id = 1").fetchone()
            except sqlite3.OperationalError:
                self._conn.execute("DROP TABLE IF EXISTS incident")
                self._conn.execute(
                    "CREATE TABLE IF NOT EXISTS incident (id INTEGER PRIMARY KEY CHECK (id = 1), body TEXT NOT NULL, revision INTEGER NOT NULL)"
                )
                row = None
            if row is None:
                self._write(fresh_state(), 1)
                self.revision = 1
            else:
                self.revision = int(row[0])
                try:
                    self._read()
                except Exception:  # noqa: BLE001 - schema from an older run
                    self._write(fresh_state(), self.revision + 1)
                    self.revision += 1

    # ------------------------------------------------------------ plumbing
    def _read(self) -> dict:
        row = self._conn.execute("SELECT body FROM incident WHERE id = 1").fetchone()
        state = json.loads(row[0]) if row else fresh_state()
        if "session" not in state or "captions" not in state:
            raise ValueError("old schema")
        state.setdefault("snapshots", [])
        return state

    def _write(self, state: dict, revision: int) -> None:
        self._conn.execute(
            "INSERT INTO incident (id, body, revision) VALUES (1, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET body = excluded.body, revision = excluded.revision",
            (json.dumps(state, ensure_ascii=False), revision),
        )

    def mutate(self, fn: Callable[[dict], Any]) -> Any:
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                state = self._read()
                result = fn(state)
                self.revision += 1
                self._write(state, self.revision)
                self._conn.execute("COMMIT")
                cloud.save(state, self.revision)
                return json.loads(json.dumps(result)) if result is not None else None
            except Exception:
                self._conn.execute("ROLLBACK")
                raise

    def get(self) -> dict:
        with self._lock:
            return self._read()

    def reset(self) -> dict:
        def fn(state: dict) -> dict:
            state.clear()
            state.update(fresh_state())
            return {"ok": True, "session": state["session"]}

        return self.mutate(fn)

    # ------------------------------------------------------------ helpers
    @staticmethod
    def _now(state: dict) -> str:
        return now_iso(state.get("clock_offset", 0.0))

    @staticmethod
    def _version(state: dict, number: int) -> Optional[dict]:
        return next((v for v in state["versions"] if v["version"] == number), None)

    @staticmethod
    def _evidence(state: dict, evidence_id: str) -> Optional[dict]:
        return next((e for e in state["evidence"] if e["id"] == evidence_id), None)

    def _activity(self, state: dict, kind: str, text: str, **extra) -> dict:
        item = {"id": _short_id("act"), "at": self._now(state), "kind": kind, "text": text}
        item.update({k: v for k, v in extra.items() if v is not None})
        state["activity"].append(item)
        del state["activity"][:-MAX_ACTIVITY]
        return item

    # ------------------------------------------------------------ activity / ui / costs
    def log(self, kind: str, text: str, **extra) -> dict:
        return self.mutate(lambda s: self._activity(s, kind, text, **extra))

    def update_activity(self, activity_id: str, **changes) -> None:
        def fn(state: dict) -> None:
            for item in state["activity"]:
                if item["id"] == activity_id:
                    item.update({k: v for k, v in changes.items() if v is not None})
                    if changes.get("status") in {"done", "error"}:
                        item["ended_at"] = self._now(state)

        self.mutate(fn)

    def caption(self, speaker: str, text: str, en: Optional[str] = None, kind: str = "heard", language: Optional[str] = None) -> dict:
        def fn(state: dict) -> dict:
            item = {"id": _short_id("cap"), "at": self._now(state), "speaker": speaker, "kind": kind, "text": text, "en": en, "language": language}
            state["captions"].append(item)
            del state["captions"][:-30]
            return item

        return self.mutate(fn)

    def set_panel(self, panel: str, reason: Optional[str] = None, focus: Optional[dict] = None) -> dict:
        if panel not in {"evidence", "handover", "memory", "history", "destination", "status"}:
            raise CaseError(422, "invalid_panel", "Unknown panel.")

        def fn(state: dict) -> dict:
            state["ui"] = {"panel": panel, "reason": reason, "at": self._now(state), "focus": focus}
            return state["ui"]

        return self.mutate(fn)

    def add_cost(self, entry: dict) -> None:
        def fn(state: dict) -> None:
            entry.setdefault("at", self._now(state))
            state["costs"].append(entry)

        self.mutate(fn)

    def count(self, metric: str) -> None:
        def fn(state: dict) -> None:
            state["metrics"][metric] = int(state["metrics"].get(metric) or 0) + 1

        self.mutate(fn)

    def set_index_status(self, clip: str, status: dict) -> None:
        def fn(state: dict) -> None:
            state["index_status"][clip] = status

        self.mutate(fn)

    # ------------------------------------------------------------ access
    def log_access(self, actor: dict, resource: str, allowed: bool, reason: str) -> None:
        def fn(state: dict) -> None:
            now = self._now(state)
            for item in reversed(state["access_log"][-40:]):
                if item["actor"] == actor["id"] and item["resource"] == resource and item["allowed"] == allowed:
                    if (parse_iso(now) - parse_iso(item["at"])).total_seconds() < 60:
                        item["count"] = item.get("count", 1) + 1
                        return
                    break
            state["access_log"].append({
                "at": now, "actor": actor["id"], "name": actor["name"], "role": actor["role"],
                "facility_id": actor.get("facility_id"), "resource": resource, "allowed": allowed, "reason": reason, "count": 1,
            })
            del state["access_log"][:-MAX_ACCESS]

        self.mutate(fn)

    # ------------------------------------------------------------ clip
    def set_clip(self, clip: str) -> dict:
        if clip not in scenario.clip_names():
            raise CaseError(422, "invalid_clip", "Use one of the registered clips.")

        def fn(state: dict) -> dict:
            if state["clip"] != clip:
                state["clip"] = clip
                for v in state["versions"]:
                    if v["status"] == "prepared":
                        v["status"] = "superseded"
                self._activity(state, "system", f"Footage switched to {scenario.clip_label(clip)}")
            return {"clip": clip}

        return self.mutate(fn)

    # ------------------------------------------------------------ evidence
    def add_evidence(self, item: dict) -> dict:
        def fn(state: dict) -> dict:
            record = {
                "id": _short_id("ev"),
                "status": "proposed",
                "created_at": self._now(state),
                "approved_by": None,
                "approved_at": None,
            }
            record.update(item)
            record["unknown"] = bool(record.get("unknown"))
            if record["unknown"]:
                record["value"] = None
            state["evidence"].append(record)
            return record

        return self.mutate(fn)

    def add_snapshot(self, item: dict) -> dict:
        def fn(state: dict) -> dict:
            state.setdefault("snapshots", [])
            record = {
                "id": _short_id("snap"),
                "created_at": self._now(state),
            }
            record.update(item)
            state["snapshots"].append(record)
            del state["snapshots"][:-80]
            self._activity(
                state,
                "capture",
                f"Snapshot · {record.get('reason') or 'auto'} @ {record.get('source_timestamp_seconds')}s",
                snapshot_id=record["id"],
            )
            return record

        return self.mutate(fn)

    def review_evidence(self, evidence_id: str, decision: str, actor: dict, channel: str = "manual") -> dict:
        if decision not in {"approved", "rejected"}:
            raise CaseError(422, "invalid_decision", "Approve or reject.")
        if actor["role"] != "crew":
            raise CaseError(403, "forbidden", "Only the assigned crew can approve evidence.")

        def fn(state: dict) -> dict:
            ev = self._evidence(state, evidence_id)
            if ev is None:
                raise CaseError(404, "not_found", "That evidence item does not exist.")
            if ev["status"] == decision:
                return ev
            if ev["status"] != "proposed":
                raise CaseError(409, "already_reviewed", f"Evidence was already {ev['status']}.")
            ev["status"] = decision
            ev["approved_by"] = actor["name"]
            ev["approved_at"] = self._now(state)
            ev["approved_via"] = channel
            if channel == "manual":
                state["metrics"]["manual_actions"] = int(state["metrics"].get("manual_actions") or 0) + 1
            label = ev.get("label") or "Evidence"
            self._activity(state, "system", f"{label} {decision} by {actor['name']}", evidence_id=ev["id"])
            return ev

        return self.mutate(fn)

    # ------------------------------------------------------------ timeline facts
    def set_facts(self, facts: list[dict], meta: dict) -> None:
        def fn(state: dict) -> None:
            state["facts"] = facts
            state["facts_meta"] = meta

        self.mutate(fn)

    # ------------------------------------------------------------ destination
    def choose_destination(self, facility_id: str, actor: dict) -> dict:
        if actor["role"] not in {"crew", "dispatch"}:
            raise CaseError(403, "forbidden", "Only the crew or dispatch can choose the destination.")
        facility = scenario.facility(facility_id)
        if facility is None:
            raise CaseError(404, "not_found", "Unknown facility.")

        def fn(state: dict) -> dict:
            current = state["destination"]
            if current and current["facility_id"] == facility_id:
                return current
            state["destination"] = {
                "facility_id": facility_id,
                "name": facility["name"],
                "short": facility["short"],
                "chosen_by": actor["name"],
                "role": actor["role"],
                "at": self._now(state),
            }
            for v in state["versions"]:
                if v["status"] == "prepared":
                    v["status"] = "superseded"
            if current:
                for alert in state["alerts"]:
                    if alert["facility_id"] == current["facility_id"] and alert["status"] in {"sent", "unanswered", "acknowledged"}:
                        alert["status"] = "cancelled"
                        alert["closed_reason"] = "Destination changed"
            state["metrics"]["manual_actions"] = int(state["metrics"].get("manual_actions") or 0) + 1
            self._activity(state, "system", f"Destination set to {facility['short']} by {actor['name']}")
            return state["destination"]

        return self.mutate(fn)

    # ------------------------------------------------------------ handover
    @staticmethod
    def _sections(state: dict) -> dict:
        observed, reported, unknown = [], [], []
        for ev in state["evidence"]:
            if ev["status"] != "approved":
                continue
            ref = {"type": "evidence", "id": ev["id"]}
            if ev.get("unknown"):
                unknown.append({"text": f"{ev['label']}: unknown. {ev.get('observation') or 'Not legible in the footage.'}", "ref": ref, "source": ev.get("source")})
            else:
                observed.append({"text": ev.get("observation") or f"{ev['label']}: {ev['value']}", "ref": ref, "source": ev.get("source"), "label": ev["label"], "value": ev.get("value")})
        for fact in state["facts"]:
            ref = {"type": "fact", "id": fact["id"]}
            src = {"type": "statement", "statement_id": fact.get("statement_id"), "start": fact.get("start"), "end": fact.get("end")}
            if fact.get("status") == "unknown":
                unknown.append({"text": f"{fact['label']}: unknown. {fact.get('basis_note') or ''}".strip(), "ref": ref, "source": src, "quote": fact.get("quote")})
            elif fact.get("basis") == "crew-reported":
                observed.append({"text": f"{fact['label']}: {fact['display']} (crew)", "ref": ref, "source": src, "quote": fact.get("quote"), "label": fact["label"], "value": fact["display"]})
            else:
                reported.append({"text": f"{fact['label']}: {fact['display']}", "ref": ref, "source": src, "quote": fact.get("quote"), "speaker": fact.get("speaker"), "label": fact["label"], "value": fact["display"]})
        return {"observed": observed, "reported": reported, "unknown": unknown}

    @staticmethod
    def _source_chip(source: dict | None, evidence: dict | None = None) -> dict | None:
        src = source or (evidence or {}).get("source") or {}
        kind = src.get("type") or ("frame" if (evidence or {}).get("source_frame_url") else None)
        if not kind and evidence and evidence.get("kind") == "audio":
            kind = "footage_audio"
        if kind in {"frame", "visual", "snapshot"} or (evidence or {}).get("source_frame_url"):
            return {
                "kind": "frame",
                "icon": "frame",
                "timestamp": (evidence or {}).get("source_timestamp_seconds") or src.get("start"),
                "frame_url": (evidence or {}).get("source_frame_url"),
                "clip": (evidence or {}).get("source_clip") or src.get("clip"),
            }
        if kind in {"footage_audio", "audio", "statement"}:
            return {
                "kind": "audio",
                "icon": "audio",
                "timestamp": src.get("start") or (evidence or {}).get("source_timestamp_seconds"),
                "start": src.get("start"),
                "end": src.get("end"),
                "clip": src.get("clip") or (evidence or {}).get("source_clip"),
            }
        return None

    @classmethod
    def build_handover_sheet(cls, state: dict, *, include_proposed: bool = True) -> dict:
        """Generic PATIENT/SITUATION/FINDINGS/ACTIONS sheet from scenario template + live captures."""
        template = scenario.handover_sheet_template()
        sections_out = []
        # Pool of candidate values from evidence, facts, snapshots, destination, ETA
        pool: list[dict] = []

        def add_pool(**kwargs):
            pool.append(kwargs)

        add_pool(
            keys=["patient_label", "identity"],
            text=state.get("patient_label") or scenario.CASE.get("patient_label"),
            unknown=False,
            source=None,
            evidence=None,
        )
        loc = (scenario.CASE.get("location") or {}).get("label")
        if loc:
            add_pool(keys=["location"], text=loc, unknown=False, source=None, evidence=None)

        seen = (state.get("unit") or {}).get("reason")
        if seen and (state.get("unit") or {}).get("confidence"):
            add_pool(keys=["presentation"], text=seen.split(" — ")[0], unknown=False, source=None, evidence=None)

        for ev in state.get("evidence") or []:
            if ev.get("status") not in {"approved", "proposed"}:
                continue
            if ev.get("status") == "proposed" and not include_proposed:
                continue
            keys = [ev.get("label") or "", ev.get("kind") or ""]
            fields = ev.get("fields") or {}
            for fk, fv in fields.items():
                val = (fv or {}).get("value")
                unk = val in (None, "", "Unknown") or bool(ev.get("unknown"))
                add_pool(
                    keys=[fk],
                    text=None if unk else (str(val) if fk in {"chief", "FAST", "care"} else f"{fk} {val}"),
                    value=val,
                    unknown=unk,
                    source=ev.get("source"),
                    evidence=ev,
                    field=fk,
                )
            # Raw speech never lands on a line; only its sorted fields and the witness statement do.
            if ev.get("kind") == "witness":
                said = ev.get("translation") or ev.get("en") or ev.get("transcript")
                add_pool(keys=["witness", "Bystander"], text=said, unknown=not said,
                         source=ev.get("source"), evidence=ev)
            elif ev.get("kind") != "audio":
                obs = ev.get("observation") or ev.get("value") or ev.get("transcript")
                translation = ev.get("translation") or ev.get("en")
                if translation and obs and translation not in str(obs):
                    obs = f"{obs} · {translation}"
                add_pool(
                    keys=[ev.get("label") or "", ev.get("kind") or "", "observation", "scene", "care", "witness", "Bystander", "Crew speech", "audio"],
                    text=obs,
                    value=ev.get("value"),
                    unknown=bool(ev.get("unknown")),
                    source=ev.get("source"),
                    evidence=ev,
                    transcript=ev.get("transcript"),
                    translation=translation,
                )

        for snap in state.get("snapshots") or []:
            fields = snap.get("fields") or {}
            for fk, fv in fields.items():
                val = (fv or {}).get("value")
                unk = val in (None, "", "Unknown")
                add_pool(
                    keys=[fk],
                    text=None if unk else f"{fk} {val}",
                    value=val,
                    unknown=unk,
                    source={"type": "frame", "start": snap.get("source_timestamp_seconds")},
                    evidence={
                        "source_frame_url": snap.get("thumbnail_url"),
                        "source_timestamp_seconds": snap.get("source_timestamp_seconds"),
                        "source_clip": snap.get("clip") or state.get("clip"),
                        "id": snap.get("id"),
                    },
                    field=fk,
                )

        for fact in state.get("facts") or []:
            unk = fact.get("status") == "unknown" or not fact.get("display")
            add_pool(
                keys=[fact.get("label") or "", "onset", "Onset time", "Accident time"],
                text=None if unk else f"{fact.get('label')}: {fact.get('display')}",
                value=fact.get("display"),
                unknown=unk,
                source={"type": "statement", "start": fact.get("start"), "end": fact.get("end")},
                evidence=None,
                quote=fact.get("quote"),
            )

        dest = state.get("destination")
        if dest:
            add_pool(
                keys=["destination"],
                text=dest.get("short") or dest.get("name"),
                unknown=False,
                source=None,
                evidence=None,
            )
        published = cls._version(state, state["published_version"]) if state.get("published_version") else None
        prepared = next((v for v in reversed(state.get("versions") or []) if v.get("status") == "prepared"), None)
        current = published or prepared
        if current:
            add_pool(
                keys=["eta"],
                text=f"{current['eta_minutes']} min",
                value=current["eta_minutes"],
                unknown=False,
                source=None,
                evidence=None,
            )

        def match_slot(slot: dict) -> dict:
            aliases = [str(a).lower() for a in (slot.get("from") or [])] + [str(slot.get("id") or "").lower(), str(slot.get("label") or "").lower()]
            best = None
            for item in reversed(pool):  # newest first
                item_keys = [str(k).lower() for k in (item.get("keys") or []) if k]
                if not any(a and (a in item_keys or any(a in k or k in a for k in item_keys)) for a in aliases):
                    continue
                # Prefer non-unknown filled values
                if item.get("unknown") and best and not best.get("unknown"):
                    continue
                if item.get("text") or item.get("value") or item.get("unknown"):
                    best = item
                    if not item.get("unknown"):
                        break
            if slot["id"] in {"care", "FAST", "chief"}:
                said = []
                for item in pool:
                    if item.get("field") == slot["id"] and not item.get("unknown") and item.get("text") not in said:
                        said.append(item["text"])
                        best = item
                if said:
                    best = {**best, "text": "; ".join(said)}
                else:
                    best = None  # only what the crew said fills these; an assistant answer never does
            chip = cls._source_chip((best or {}).get("source"), (best or {}).get("evidence"))
            if best and (best.get("text") or best.get("value")) and not best.get("unknown"):
                return {
                    "id": slot["id"],
                    "label": slot.get("label") or slot["id"],
                    "text": best.get("text") or str(best.get("value")),
                    "unknown": False,
                    "source_chip": chip,
                    "evidence_id": ((best.get("evidence") or {}) or {}).get("id"),
                    "status": ((best.get("evidence") or {}) or {}).get("status"),
                }
            return {
                "id": slot["id"],
                "label": slot.get("label") or slot["id"],
                "text": "Unknown",
                "unknown": True,
                "source_chip": chip,
                "evidence_id": ((best or {}).get("evidence") or {}).get("id") if best else None,
                "status": None,
            }

        for sec in template.get("sections") or []:
            lines = [match_slot(slot) for slot in (sec.get("slots") or [])]
            sections_out.append({"id": sec["id"], "label": sec.get("label") or sec["id"], "lines": lines})

        return {
            "sections": sections_out,
            "destination": dest,
            "incident_id": getattr(config, "ACTIVE_INCIDENT_ID", None),
        }

    @staticmethod
    def _sheet_line_key(section_id: str, line: dict) -> str:
        return f"{section_id}:{line.get('id')}:{line.get('text')}"

    @classmethod
    def _diff_sheets(cls, previous_sections: dict | None, current_sheet: dict) -> list[dict]:
        """Highlight lines that changed between published versions."""
        changed = []
        # previous may be legacy observed/reported/unknown OR sheet sections
        prev_texts = set()
        if previous_sections:
            if "observed" in previous_sections or "reported" in previous_sections:
                for bucket in ("observed", "reported", "unknown"):
                    for item in previous_sections.get(bucket) or []:
                        prev_texts.add((item.get("text") or "").strip())
            elif "sections" in previous_sections:
                for sec in previous_sections.get("sections") or []:
                    for line in sec.get("lines") or []:
                        prev_texts.add((line.get("text") or "").strip())
        for sec in current_sheet.get("sections") or []:
            for line in sec.get("lines") or []:
                text = (line.get("text") or "").strip()
                if text and text != "Unknown" and text not in prev_texts:
                    changed.append({**line, "section": sec.get("id"), "changed": True})
        return changed

    @staticmethod
    def _readback(version: dict, previous: Optional[dict]) -> str:
        parts = [f"Handover version {version['version']} for {version['destination']['short']}, ETA {version['eta_minutes']} minutes."]
        if previous and previous["eta_minutes"] != version["eta_minutes"]:
            parts = [f"Version {version['version']}: ETA changes from {previous['eta_minutes']} to {version['eta_minutes']} minutes. Everything else is unchanged."]
            return " ".join(parts)
        known, unknown = [], []
        for sec in (version.get("sheet") or {}).get("sections") or []:
            for line in sec.get("lines") or []:
                if line["id"] in {"identity", "destination", "eta", "location"}:
                    continue
                (unknown if line.get("unknown") else known).append(
                    line["label"] if line.get("unknown") else f"{line['label']}: {str(line['text']).rstrip('.')}")
        if known:
            parts.append("; ".join(known) + ".")
        if unknown:
            parts.append("Unknown: " + ", ".join(unknown) + ".")
        return " ".join(parts)

    def prepare(self, eta_minutes: int, *, actor: dict, via: str = "manual", idempotency_key: Optional[str] = None) -> dict:
        if actor["role"] != "crew":
            raise CaseError(403, "forbidden", "Only the assigned crew can draft the handover.")
        try:
            eta = int(eta_minutes)
        except (TypeError, ValueError):
            raise CaseError(422, "invalid_eta", "ETA must be a whole number of minutes.")
        if eta < 1 or eta > 180:
            raise CaseError(422, "invalid_eta", "ETA must be between 1 and 180 minutes.")

        def fn(state: dict) -> dict:
            if idempotency_key and f"prepare:{idempotency_key}" in state["idempotency"]:
                found = self._version(state, int(state["idempotency"][f"prepare:{idempotency_key}"]))
                if found:
                    return found
            dest = state["destination"]
            if not dest:
                raise CaseError(409, "destination_required", "Choose the destination hospital first. The care team decides.")
            facility = scenario.facility(dest["facility_id"])
            for v in state["versions"]:
                if v["status"] == "prepared":
                    v["status"] = "superseded"
            number = max((v["version"] for v in state["versions"]), default=0) + 1
            previous = self._version(state, state["published_version"]) if state["published_version"] else None
            sheet = self.build_handover_sheet(state, include_proposed=False)
            version = {
                "version": number,
                "status": "prepared",
                "case_id": state["case_id"],
                "patient": scenario.CASE["patient_label"],
                "eta_minutes": eta,
                "destination": {"facility_id": facility["id"], "name": facility["name"], "short": facility["short"]},
                "sections": self._sections(state),
                "sheet": sheet,
                "created_at": self._now(state),
                "created_via": via,
                "approved_by": None,
                "approved_at": None,
                "approval_phrase": None,
                "based_on": previous["version"] if previous else None,
            }
            version["readback"] = self._readback(version, previous)
            state["versions"].append(version)
            if via == "manual":
                state["metrics"]["manual_actions"] = int(state["metrics"].get("manual_actions") or 0) + 1
            if idempotency_key:
                state["idempotency"][f"prepare:{idempotency_key}"] = number
            self._activity(state, "system", f"Draft v{number} prepared · ETA {eta} min")
            return version

        return self.mutate(fn)

    def approve(self, version_number: int, *, actor: dict, phrase: Optional[str] = None, via: str = "manual", idempotency_key: Optional[str] = None) -> dict:
        if actor["role"] != "crew":
            raise CaseError(403, "forbidden", "Only the assigned crew can approve the handover.")
        number = int(version_number)

        def fn(state: dict) -> dict:
            if idempotency_key:
                mapped = state["idempotency"].get(f"approve:{idempotency_key}")
                if mapped is not None and int(mapped) != number:
                    raise CaseError(409, "idempotency_conflict", "This retry key was used for another version.", version=int(mapped))
            target = self._version(state, number)
            if target is None:
                raise CaseError(404, "not_found", f"Version {number} does not exist.")
            if target["status"] == "committed":
                if state["published_version"] == number:
                    return target
                raise CaseError(409, "stale_approval", f"v{number} is older than the published v{state['published_version']}. It was not re-sent.", version=number, published_version=state["published_version"])
            if target["status"] != "prepared":
                raise CaseError(409, "stale_approval", f"v{number} was replaced before approval and was not sent.", version=number, published_version=state["published_version"])
            target["status"] = "committed"
            target["approved_by"] = actor["name"]
            target["approved_at"] = self._now(state)
            target["approval_phrase"] = phrase
            target["approved_via"] = via
            state["published_version"] = number
            if idempotency_key:
                state["idempotency"][f"approve:{idempotency_key}"] = number
            facility_id = target["destination"]["facility_id"]
            for alert in state["alerts"]:
                if alert["status"] in {"sent", "unanswered"}:
                    alert["status"] = "superseded"
                    alert["closed_reason"] = f"Replaced by v{number}"
            for fu in state["followups"]:
                if fu["status"] == "open":
                    fu["status"] = "resolved"
                    fu["resolved_at"] = self._now(state)
                    fu["resolution"] = f"Superseded by v{number}; new alert sent"
            state["alerts"].append({
                "id": _short_id("al"), "version": number, "facility_id": facility_id, "eta_minutes": target["eta_minutes"],
                "sent_at": self._now(state), "status": "sent", "acknowledged_at": None, "acknowledged_by": None,
            })
            facility = scenario.facility(facility_id)
            task = state["bay_task"]
            if task is None or task["facility_id"] != facility_id:
                state["bay_task"] = {
                    "id": _short_id("task"), "title": "Check bay readiness", "facility_id": facility_id,
                    "assigned_to": facility["nurse"]["name"], "assigned_role": "Receiving nurse",
                    "detail": "Approved handover and source clips", "status": "open",
                    "created_at": self._now(state), "ready_at": None, "actor": None,
                }
            if not state["metrics"]["first_publish_at"]:
                state["metrics"]["first_publish_at"] = self._now(state)
            if via == "manual":
                state["metrics"]["manual_actions"] = int(state["metrics"].get("manual_actions") or 0) + 1
            self._activity(state, "system", f"v{number} approved by {actor['name']} and sent to {facility['short']}")
            return target

        return self.mutate(fn)

    # ------------------------------------------------------------ hospital
    def acknowledge(self, alert_version: int, *, actor: dict, idempotency_key: Optional[str] = None) -> dict:
        if actor["role"] != "hospital":
            raise CaseError(403, "forbidden", "Only receiving staff acknowledge alerts.")
        number = int(alert_version)

        def fn(state: dict) -> dict:
            if idempotency_key and f"ack:{idempotency_key}" in state["idempotency"]:
                return state["idempotency"][f"ack:{idempotency_key}"]
            alert = next((a for a in state["alerts"] if a["version"] == number and a["facility_id"] == actor.get("facility_id")), None)
            if alert is None:
                raise CaseError(404, "not_found", f"No alert v{number} was sent to your facility.")
            latest = state["published_version"]
            accepted = number == latest and alert["status"] in {"sent", "unanswered", "acknowledged"}
            if accepted:
                already = alert["status"] == "acknowledged"
                alert["status"] = "acknowledged"
                alert["acknowledged_at"] = alert["acknowledged_at"] or self._now(state)
                alert["acknowledged_by"] = alert["acknowledged_by"] or actor["name"]
                for fu in state["followups"]:
                    if fu["alert_id"] == alert["id"] and fu["status"] == "open":
                        fu["status"] = "resolved"
                        fu["resolved_at"] = self._now(state)
                        fu["resolution"] = "Hospital acknowledged after dispatch follow-up"
                if not state["metrics"]["first_ack_latest_at"]:
                    state["metrics"]["first_ack_latest_at"] = self._now(state)
                result = {"accepted": True, "alert_version": number, "covers_latest": True, "reason": None, "at": alert["acknowledged_at"], "actor": actor["name"]}
                if not already:
                    state["ack_attempts"].append(result)
                    self._activity(state, "system", f"{actor['name']} acknowledged v{number}")
            else:
                latest_alert = next((a for a in state["alerts"] if a["version"] == latest), None)
                reason = f"Acknowledgment of v{number} does not cover v{latest}" + (f" (ETA {latest_alert['eta_minutes']} min)" if latest_alert else "") + ". v" + str(latest) + " is still pending."
                result = {"accepted": False, "alert_version": number, "covers_latest": False, "reason": reason, "at": self._now(state), "actor": actor["name"]}
                state["ack_attempts"].append(result)
                self._activity(state, "system", f"Late acknowledgment of v{number} rejected; v{latest} still pending")
            if idempotency_key:
                state["idempotency"][f"ack:{idempotency_key}"] = result
            return result

        return self.mutate(fn)

    def mark_bay(self, status: str, *, actor: dict, note: Optional[str] = None) -> dict:
        if actor["role"] != "hospital":
            raise CaseError(403, "forbidden", "Only the receiving nurse marks the bay.")
        if status not in {"ready", "open"}:
            raise CaseError(422, "invalid_bay", "Bay status must be ready or open.")

        def fn(state: dict) -> dict:
            task = state["bay_task"]
            if task is None or task["facility_id"] != actor.get("facility_id"):
                raise CaseError(409, "no_task", "No bay check is assigned to your facility.")
            if task["status"] == status:
                return task
            task["status"] = status
            task["actor"] = actor["name"]
            task["note"] = note
            task["ready_at"] = self._now(state) if status == "ready" else None
            if status == "ready" and not state["metrics"]["bay_ready_at"]:
                state["metrics"]["bay_ready_at"] = task["ready_at"]
            self._activity(state, "system", f"Bay {'ready' if status == 'ready' else 'reopened'} · {actor['name']}")
            return task

        return self.mutate(fn)

    # ------------------------------------------------------------ dispatch
    def check_timeouts(self) -> int:
        state = self.get()
        now = parse_iso(now_iso(state.get("clock_offset", 0.0)))
        due = [a["id"] for a in state["alerts"] if a["status"] == "sent" and (now - parse_iso(a["sent_at"])).total_seconds() >= config.ALERT_TIMEOUT_SECONDS]
        if not due:
            return 0

        def fn(state: dict) -> int:
            opened = 0
            for alert in state["alerts"]:
                if alert["id"] in due and alert["status"] == "sent":
                    alert["status"] = "unanswered"
                    facility = scenario.facility(alert["facility_id"])
                    state["followups"].append({
                        "id": _short_id("fu"), "alert_id": alert["id"], "version": alert["version"], "facility_id": alert["facility_id"],
                        "opened_at": self._now(state), "reason": f"No acknowledgment of v{alert['version']} from {facility['short']} within {config.ALERT_TIMEOUT_SECONDS}s",
                        "status": "open", "resolved_at": None, "resolution": None,
                    })
                    self._activity(state, "system", f"v{alert['version']} unanswered · moved to dispatch follow-up")
                    opened += 1
            return opened

        return self.mutate(fn)

    def resolve_followup(self, followup_id: str, *, actor: dict, note: str) -> dict:
        if actor["role"] != "dispatch":
            raise CaseError(403, "forbidden", "Only dispatch resolves follow-ups.")

        def fn(state: dict) -> dict:
            fu = next((f for f in state["followups"] if f["id"] == followup_id), None)
            if fu is None:
                raise CaseError(404, "not_found", "Unknown follow-up.")
            if fu["status"] == "open":
                fu["status"] = "in_progress"
                fu["note"] = note
                fu["handled_by"] = actor["name"]
                fu["handled_at"] = self._now(state)
            return fu

        return self.mutate(fn)

    def advance_clock(self, seconds: float) -> dict:
        def fn(state: dict) -> dict:
            state["clock_offset"] = float(state.get("clock_offset", 0.0)) + float(seconds)
            self._activity(state, "system", f"Demo clock advanced {int(seconds)}s")
            return {"clock_offset": state["clock_offset"]}

        result = self.mutate(fn)
        self.check_timeouts()
        return result

    # ------------------------------------------------------------ body unit
    def activate_unit(self, *, reason: str, confidence: float, pre_roll_retained: bool = True) -> dict:
        def fn(state: dict) -> dict:
            unit = state.setdefault("unit", {"state": "standby"})
            if unit.get("state") in {"activated", "capturing", "handover", "closed"}:
                return unit
            unit.update({
                "state": "activated",
                "reason": reason,
                "confidence": float(confidence),
                "activated_at": self._now(state),
                "pre_roll_retained": bool(pre_roll_retained),
                "recording": True,
            })
            self._activity(state, "unit", f"Body unit activated · {reason}", confidence=confidence)
            return unit

        return self.mutate(fn)

    def set_unit_state(self, new_state: str, **extra) -> dict:
        allowed = {"standby", "sensing", "activated", "capturing", "handover", "closed"}
        if new_state not in allowed:
            raise CaseError(422, "invalid_unit_state", "Unknown unit state.")

        def fn(state: dict) -> dict:
            unit = state.setdefault("unit", {"state": "standby"})
            unit["state"] = new_state
            if new_state in {"activated", "capturing"}:
                unit["recording"] = True
            if new_state in {"standby", "closed"}:
                unit["recording"] = False
            unit.update({k: v for k, v in extra.items() if v is not None})
            self._activity(state, "unit", f"Unit → {new_state}")
            return unit

        return self.mutate(fn)

    def discard_unit(self) -> dict:
        def fn(state: dict) -> dict:
            state["unit"] = {
                "state": "standby", "reason": "false_alarm", "confidence": None,
                "activated_at": None, "pre_roll_retained": False, "recording": False,
            }
            state["evidence"] = [e for e in state["evidence"] if e.get("status") == "approved"]
            self._activity(state, "unit", "False alarm · pre-roll discarded")
            return state["unit"]

        return self.mutate(fn)

    # ------------------------------------------------------------ views
    @staticmethod
    def _enrich_metrics(state: dict) -> dict:
        """Derived demo metrics: time to ack pre-alert, manual interactions, bay ready."""
        m = dict(state.get("metrics") or {})
        opened = state.get("opened_at") or state.get("unit", {}).get("activated_at")
        pub = m.get("first_publish_at")
        ack = m.get("first_ack_latest_at")
        bay = m.get("bay_ready_at")

        def delta(a, b):
            if not a or not b:
                return None
            try:
                return round((parse_iso(b) - parse_iso(a)).total_seconds(), 1)
            except Exception:  # noqa: BLE001
                return None

        m["seconds_to_first_publish"] = delta(opened, pub)
        m["seconds_publish_to_ack"] = delta(pub, ack)
        m["seconds_ack_to_bay_ready"] = delta(ack, bay)
        m["seconds_publish_to_bay_ready"] = delta(pub, bay)
        m["manual_interactions"] = int(m.get("manual_actions") or 0)
        m["voice_turns"] = int(m.get("voice_turns") or 0)
        return m

    def public_view(self) -> dict:
        state = self.get()
        self.check_timeouts()
        state = self.get()
        dest = state["destination"]
        # Never drop hospital short name from the sheet heading
        if dest and not dest.get("short"):
            fac = scenario.facility(dest.get("facility_id"))
            if fac:
                dest = {**dest, "short": fac["short"], "name": dest.get("name") or fac["name"]}
        return {
            "case_id": state["case_id"],
            "session": state["session"],
            "opened_at": state["opened_at"],
            "revision": self.revision,
            "clip": state["clip"],
            "playlist": state.get("playlist") or scenario.playlist(),
            "patient_label": state.get("patient_label"),
            "simulation_notice": state.get("simulation_notice"),
            "destination": dest,
            "evidence": state["evidence"],
            "snapshots": state.get("snapshots") or [],
            "facts": state["facts"],
            "facts_meta": state["facts_meta"],
            "versions": state["versions"],
            "published_version": state["published_version"],
            "alerts": state["alerts"],
            "ack_attempts": state["ack_attempts"],
            "followups": state["followups"],
            "bay_task": state["bay_task"],
            "activity": state["activity"],
            "captions": state["captions"],
            "costs": state["costs"],
            "metrics": self._enrich_metrics(state),
            "ui": state["ui"],
            "unit": state.get("unit"),
            "access_log": state["access_log"],
            "command": state.get("command") or {"diverted": [], "reroute": None, "messages": []},
            "timeline_anchors": scenario.CASE.get("timeline_anchors", []),
            "sheet": self.build_handover_sheet(state, include_proposed=True),
            "incident_id": getattr(config, "ACTIVE_INCIDENT_ID", None),
        }

    def hospital_view(self, facility_id: str) -> dict:
        state = self.get()
        self.check_timeouts()
        state = self.get()
        published = self._version(state, state["published_version"]) if state["published_version"] else None
        if published and published["destination"]["facility_id"] != facility_id:
            published = None
        alerts = [a for a in state["alerts"] if a["facility_id"] == facility_id]
        approved_ids = set()
        what_changed = None
        if published:
            for section in published["sections"].values():
                for item in section:
                    ref = item.get("ref") or {}
                    if ref.get("type") == "evidence":
                        approved_ids.add(ref["id"])
            prev_n = published.get("based_on")
            previous = self._version(state, prev_n) if prev_n else None
            if previous:
                cur_sheet = published.get("sheet") or self.build_handover_sheet(state, include_proposed=False)
                changed_lines = self._diff_sheets(previous.get("sheet") or previous.get("sections"), cur_sheet)
                what_changed = {
                    "from_version": previous["version"],
                    "to_version": published["version"],
                    "eta": {"from": previous["eta_minutes"], "to": published["eta_minutes"]},
                    "previous_summary": previous.get("readback"),
                    "current_summary": published.get("readback"),
                    "changed_lines": changed_lines,
                    "eta_only": previous["eta_minutes"] != published["eta_minutes"] and not changed_lines,
                }
        evidence = [e for e in state["evidence"] if e["id"] in approved_ids and e.get("status") == "approved"]
        bay = state["bay_task"] if state.get("bay_task") and state["bay_task"]["facility_id"] == facility_id else None
        sheet = None
        changed_ids = set()
        if published:
            sheet = published.get("sheet") or self.build_handover_sheet(state, include_proposed=False)
            if what_changed and what_changed.get("changed_lines"):
                changed_ids = {f"{c.get('section')}:{c.get('id')}" for c in what_changed["changed_lines"]}
            if what_changed and what_changed.get("eta") and what_changed["eta"]["from"] != what_changed["eta"]["to"]:
                changed_ids.add("actions:eta")
        reroute = (state.get("command") or {}).get("reroute")
        diverted = reroute if reroute and reroute["status"] == "done" and reroute["from_id"] == facility_id else None
        return {
            "diverted_away": diverted,
            "case_id": state["case_id"],
            "facility_id": facility_id,
            "published": published,
            "alerts": alerts,
            "ack_attempts": [a for a in state["ack_attempts"] if True],
            "bay_task": bay,
            "evidence": evidence,
            "what_changed": what_changed,
            "sheet": sheet,
            "changed_line_ids": sorted(changed_ids),
            "activity": [a for a in state["activity"] if a.get("kind") in {"system", "unit"}][-40:],
            "revision": self.revision,
            "simulation_notice": state.get("simulation_notice"),
            "patient_label": state.get("patient_label"),
        }


_stores: dict[Path, CaseStore] = {}
_store_lock = threading.Lock()


def get_store() -> CaseStore:
    key = cases.CASE.get()
    path = config.CASE_DB.parent / "guests" / f"{key}.sqlite" if key else config.CASE_DB
    with _store_lock:
        if path not in _stores:
            _stores[path] = CaseStore(path)
        return _stores[path]


def reset_singleton() -> None:
    with _store_lock:
        _stores.clear()


def wait_revision(after: int, timeout: float = 15.0) -> int:
    deadline = time.monotonic() + timeout
    store = get_store()
    while time.monotonic() < deadline:
        if store.revision != after:
            return store.revision
        time.sleep(0.1)
    return store.revision
