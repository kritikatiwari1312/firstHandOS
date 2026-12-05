"""Report STT window timings (cold vs cached) for overnight SPEED claim."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from server import config, incidents, scenario  # noqa: E402
from server.providers import stt as stt_provider  # noqa: E402
from server import tools  # noqa: E402


def main() -> int:
    incidents.ensure_active()
    stt_provider.warm()
    report = {"windows": []}
    for inc in incidents.list_incidents():
        incidents.apply_incident(inc["id"])
        manifest = scenario.footage_manifest() or {}
        for name in manifest.get("playlist") or []:
            entry = scenario.clip_manifest_entry(name)
            path = scenario.clip_path(name)
            if not path:
                continue
            for kind, start, end in tools._windows_for_entry(entry):
                language = tools._stt_language_for(kind)
                prompt = tools._stt_prompt_for(kind, language)
                t0 = time.monotonic()
                r1 = stt_provider.transcribe_window(path, start, end, prompt=prompt, language=language)
                t1 = time.monotonic() - t0
                t0 = time.monotonic()
                r2 = stt_provider.transcribe_window(path, start, end, prompt=prompt, language=language)
                t2 = time.monotonic() - t0
                row = {
                    "incident": inc["id"],
                    "clip": name,
                    "kind": kind,
                    "start": start,
                    "end": end,
                    "language": language,
                    "first_seconds": r1.get("seconds"),
                    "first_cached": r1.get("cached"),
                    "first_wall": round(t1, 2),
                    "second_seconds": r2.get("seconds"),
                    "second_cached": r2.get("cached"),
                    "second_wall": round(t2, 2),
                    "transcript_preview": (r1.get("text") or "")[:120],
                }
                report["windows"].append(row)
                print(json.dumps(row, ensure_ascii=False))
    out = config.DATA_DIR / "cache" / "stt_timings.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print("wrote", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
