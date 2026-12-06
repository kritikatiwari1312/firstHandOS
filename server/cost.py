"""Token usage per model call. Counts are measured; no price table is kept."""
from __future__ import annotations

from typing import Any

from . import config


def summarize(entries: list[Any]) -> dict:
    rows = []
    for item in entries or []:
        if hasattr(item, "model_dump"):
            rows.append(item.model_dump())
        elif isinstance(item, dict):
            rows.append(item)
    total = round(sum(float(r.get("usd") or 0) for r in rows), 6)
    return {
        "count": len(rows),
        "total_usd": total,
        "input_tokens": sum(int(r.get("input_tokens") or 0) for r in rows),
        "output_tokens": sum(int(r.get("output_tokens") or 0) for r in rows),
        "entries": rows[-20:],
        "provider": config.MODEL_PROVIDER,
    }


def from_usage(op: str, model: str, usage, *, path: str = "generateContent") -> dict:
    prompt = int(getattr(usage, "prompt_token_count", 0) or getattr(usage, "prompt_tokens", 0) or 0)
    candidates = int(getattr(usage, "candidates_token_count", 0) or getattr(usage, "completion_tokens", 0) or 0)
    usd = 0.0  # token counts are measured; no price table is kept
    return {
        "op": op,
        "model": config.model_label(model),
        "input_tokens": prompt,
        "output_tokens": candidates,
        "usd": usd,
        "path": path,
    }
