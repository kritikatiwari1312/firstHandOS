"""Google Cloud persistence: the case in Firestore, each sent report in Cloud Storage.

Off unless FIRESTORE_DATABASE / GCS_BUCKET are set. Writes run on one background thread
so a slow network never delays the crew.
"""
from __future__ import annotations

import json
import os
import queue
import threading
from functools import lru_cache

DATABASE = os.getenv("FIRESTORE_DATABASE", "").strip()
BUCKET = os.getenv("GCS_BUCKET", "").strip()
PROJECT = os.getenv("VERTEX_PROJECT", "").strip() or "autoreivs-app"

_QUEUE: queue.Queue = queue.Queue()
_SENT: set = set()


@lru_cache(maxsize=1)
def _db():
    from google.cloud import firestore

    return firestore.Client(project=PROJECT, database=DATABASE)


@lru_cache(maxsize=1)
def _bucket():
    from google.cloud import storage

    return storage.Client(project=PROJECT).bucket(BUCKET)


def _write(state: dict, revision: int) -> None:
    case = f"{state.get('case_id')}-{state.get('session')}"
    if DATABASE:
        _db().collection("cases").document(case).set({"revision": revision, "state": json.dumps(state, ensure_ascii=False)})
    if BUCKET:
        for version in state.get("versions") or []:
            key = f"reports/{case}/v{version['version']}.json"
            if version.get("status") == "committed" and key not in _SENT:
                _bucket().blob(key).upload_from_string(json.dumps(version, ensure_ascii=False), content_type="application/json")
                _SENT.add(key)


def _worker() -> None:
    while True:
        item = _QUEUE.get()
        while not _QUEUE.empty():  # only the newest state of a case needs writing
            item = _QUEUE.get()
        try:
            _write(*item)
        except Exception as exc:  # noqa: BLE001
            print(f"Cloud persistence failed: {exc.__class__.__name__}: {exc}"[:300])


if DATABASE or BUCKET:
    threading.Thread(target=_worker, daemon=True).start()


def save(state: dict, revision: int) -> None:
    if DATABASE or BUCKET:
        _QUEUE.put((json.loads(json.dumps(state)), revision))


def status() -> str:
    parts = (["firestore"] if DATABASE else []) + (["cloud-storage"] if BUCKET else [])
    return "+".join(parts + ["sqlite"])
