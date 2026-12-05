"""Live layer for the console: footage analysis tracks, timed speech and decision support.

The analysis track (boxes + observations) is computed from the footage by the vision model,
carried between keyframes by optical flow, and cached on disk.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import threading
from pathlib import Path

import cv2
import numpy as np

from . import config, model_calls, scenario, tools, vision

_LOCK = threading.Lock()
KEY_EVERY = 2.5
FPS = 10
KINDS = {"patient", "responder_hands", "monitor"}

KEY_PROMPT = (
    "This is a 960 by 540 pixel frame from an EMS body camera. Return only JSON: "
    '{"boxes":[{"kind":"patient|responder_hands|monitor","label":"max 3 words","x1":0,"y1":0,"x2":0,"y2":0}],'
    '"observation":"one short factual sentence, max 14 words, about the patient or the care being given"}. '
    "Locate the patient (the person being cared for), each gloved hand, and the medical monitor if visible. "
    "Coordinates are pixels of this image and must tightly enclose the object. Never guess diagnoses, names or readings."
)


GEMINI_KEY_PROMPT = (
    "This is a frame from an EMS body camera. Return only JSON: "
    '{"boxes":[{"kind":"patient|responder_hands|monitor","label":"max 3 words","box_2d":[ymin,xmin,ymax,xmax]}],'
    '"observation":"one short factual sentence, max 14 words, about the patient or the care being given"}. '
    "Detect the patient (the person being cared for), each gloved hand, and the medical monitor if visible. "
    "box_2d is on a 0-1000 grid. Never guess diagnoses, names or readings."
)


def _track_path(clip: str) -> Path:
    path = scenario.clip_path(clip)
    stamp = f"{clip}:{path.stat().st_size}:{config.VISION_MODEL}"
    folder = config.CACHE_DIR / "tracks"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{hashlib.sha1(stamp.encode()).hexdigest()}.json"


def _ask_json(content, model=None) -> dict:
    payload = model_calls.complete([{"role": "user", "content": content}], model=model)
    text = ((payload.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
    return vision._parse_json(text)


def _analyse_frame(jpeg: bytes) -> dict:
    url = "data:image/jpeg;base64," + base64.b64encode(jpeg).decode("ascii")
    gem = config.MODEL_PROVIDER == "gemini"
    try:
        data = _ask_json([{"type": "image_url", "image_url": {"url": url}}, {"type": "text", "text": GEMINI_KEY_PROMPT if gem else KEY_PROMPT}])
    except Exception:  # noqa: BLE001
        return {"boxes": [], "observation": "", "failed": True}
    boxes = []
    for b in data.get("boxes") or []:
        try:
            if gem:  # Gemini's native format: [ymin, xmin, ymax, xmax] on a 0-1000 grid
                ymin, xmin, ymax, xmax = (float(v) for v in b["box_2d"])
                b = {**b, "x1": xmin * 0.96, "x2": xmax * 0.96, "y1": ymin * 0.54, "y2": ymax * 0.54}
            x1, x2 = (min(960.0, max(0.0, float(b[k]))) / 960 for k in ("x1", "x2"))
            y1, y2 = (min(540.0, max(0.0, float(b[k]))) / 540 for k in ("y1", "y2"))
        except (KeyError, TypeError, ValueError):
            continue
        if b.get("kind") in KINDS and x2 - x1 > 0.03 and y2 - y1 > 0.03:
            boxes.append({"kind": b["kind"], "label": str(b.get("label") or b["kind"])[:28], "box": [x1, y1, x2, y2]})
    return {"boxes": boxes[:4], "observation": str(data.get("observation") or "")[:120]}


def _key(path, t: float) -> dict:
    try:
        jpeg = vision.extract_jpeg(path, t, scale_width=960)
    except RuntimeError:
        return {"boxes": [], "observation": ""}
    return _analyse_frame(jpeg)


def _shift(prev, cur, box):
    """Move a box by the median optical flow of the corners inside it. None when lost."""
    h, w = prev.shape
    x1, y1, x2, y2 = box
    mask = np.zeros_like(prev)
    mask[int(y1 * h) : int(y2 * h), int(x1 * w) : int(x2 * w)] = 255
    pts = cv2.goodFeaturesToTrack(prev, 40, 0.01, 4, mask=mask)
    if pts is None:
        return None
    nxt, ok, _ = cv2.calcOpticalFlowPyrLK(prev, cur, pts, None, winSize=(21, 21), maxLevel=3)
    good = ok.ravel() == 1
    if good.sum() < 5:
        return None
    dx, dy = np.median((nxt - pts).reshape(-1, 2)[good], axis=0)
    if abs(dx) > w * 0.12 or abs(dy) > h * 0.12:
        return None
    moved = [x1 + dx / w, y1 + dy / h, x2 + dx / w, y2 + dy / h]
    return [round(float(min(1, max(0, v))), 4) for v in moved]


def _scene_cut(a, b) -> bool:
    return float(np.mean(cv2.absdiff(a, b))) > 55


def build_track(clip: str) -> dict:
    from concurrent.futures import ThreadPoolExecutor

    out = _track_path(clip)
    if out.exists():
        return json.loads(out.read_text(encoding="utf-8"))
    if config.MODEL_PROVIDER == "mock" or not config.model_ready():
        return {"frames": [], "observations": []}
    with _LOCK:
        if out.exists():
            return json.loads(out.read_text(encoding="utf-8"))
        path = scenario.clip_path(clip)
        duration = vision.clip_duration(path)
        times = [round(t, 2) for t in np.arange(0.6, max(0.7, duration - 0.3), KEY_EVERY)]
        with ThreadPoolExecutor(4) as pool:
            keys = list(pool.map(lambda t: _key(path, t), times))

        cap = cv2.VideoCapture(str(path))
        fps = cap.get(cv2.CAP_PROP_FPS) or 24
        step = max(1, round(fps / FPS))
        frames, grays, index = [], [], 0
        while True:
            ok, img = cap.read()
            if not ok:
                break
            if index % step == 0:
                grays.append((index / fps, cv2.cvtColor(cv2.resize(img, (640, 360)), cv2.COLOR_BGR2GRAY)))
            index += 1
        cap.release()

        live: list[dict] = []
        previous = None
        next_key = 0
        for t, gray in grays:
            if previous is not None:
                if _scene_cut(previous, gray):
                    live = []
                else:
                    moved = []
                    for item in live:
                        box = _shift(previous, gray, item["box"])
                        if box and box[2] - box[0] > 0.02 and box[3] - box[1] > 0.02:
                            moved.append({**item, "box": box})
                    live = moved
            if next_key < len(times) and t >= times[next_key]:
                live = [dict(b) for b in keys[next_key]["boxes"]]
                next_key += 1
            frames.append({"t": round(t, 2), "boxes": live})
            previous = gray
        track = {
            "frames": frames,
            "observations": [{"t": t, "text": k["observation"]} for t, k in zip(times, keys) if k["observation"]],
        }
        # A run with failed frames is used once but not kept, so the gap is retried next time.
        if any(k["boxes"] for k in keys) and not any(k.get("failed") for k in keys):
            out.write_text(json.dumps(track), encoding="utf-8")
        return track


def speech(clip: str) -> list[dict]:
    """Word-timed speech in clip time, from the same cached transcription the record uses."""
    from .providers import stt as stt_provider

    path = scenario.clip_path(clip)
    entry = scenario.clip_manifest_entry(clip)
    lines = []
    for kind, start, end in tools._windows_for_entry(entry):
        language = tools._stt_language_for(kind)
        result = stt_provider.transcribe_window(
            path, start, end, prompt=tools._stt_prompt_for(kind, language), language=language
        )
        for seg in result.get("segments") or []:
            words = [{"w": w["w"], "t": round(start + float(w["start"]), 2)} for w in seg.get("words") or []]
            if not words:
                continue
            text = (seg.get("text") or "").strip()
            lines.append(
                {
                    "speaker": "Crew" if kind != "witness" else "Bystander",
                    "t": words[0]["t"],
                    "end": round(start + float(seg.get("end") or 0), 2),
                    "words": words,
                    "text": text,
                    "en": tools._llm_translate_hi_en(text) if tools._is_hindi_script(text) else None,
                }
            )
    return sorted(lines, key=lambda line: line["t"])


FACTS_PROMPT = (
    "These are numbered sentences an EMS crew said, with the audio they came from. Return only JSON: "
    '{"facts":[{"line":sentence number,"label":"Blood glucose|Stroke screen|Care|Transport","value":"under 60 characters"}]}. '
    "Only what is explicitly said, keeping every number and result such as 'normal'. The rough transcript may have "
    "mistakes, so trust the audio. Skip greetings and reassurance. Never infer.\n\n"
)


def facts(clip: str) -> list[dict]:
    """Report facts from crew speech, each tied to the sentence and second it was said."""
    path = scenario.clip_path(clip)
    disk = config.CACHE_DIR / "facts" / f"{path.stem}-{path.stat().st_size}-{config.MODEL_PROVIDER}.json"
    if disk.exists():
        return json.loads(disk.read_text(encoding="utf-8"))
    if config.MODEL_PROVIDER == "mock" or not config.model_ready():
        return []
    sentences, current = [], []
    for line in speech(clip):
        for word in line["words"]:
            current.append(word)
            if word["w"].rstrip().endswith((".", "?", "!")):
                sentences.append(current)
                current = []
        if current:
            sentences.append(current)
            current = []
    if not sentences:
        return []
    said = [{"start": s[0]["t"], "end": s[-1]["t"] + 0.5, "quote": "".join(w["w"] for w in s).strip()} for s in sentences]
    text = FACTS_PROMPT + "\n".join(f"{i}. {s['quote']}" for i, s in enumerate(said))
    content = [{"type": "text", "text": text}]
    if config.MODEL_PROVIDER == "gemini":
        wav = tools._extract_clip_audio(path, 0.0, said[-1]["end"] + 0.5)
        url = "data:audio/wav;base64," + base64.b64encode(wav.read_bytes()).decode()
        content.insert(0, {"type": "image_url", "image_url": {"url": url}})
    found = []
    for f in _ask_json(content, model=config.TEXT_MODEL).get("facts") or []:
        i = f.get("line")
        if isinstance(i, int) and 0 <= i < len(said) and f.get("value"):
            found.append({**said[i], "label": str(f.get("label") or "Care")[:24], "value": str(f["value"])[:80]})
    found.sort(key=lambda f: f["end"])
    if found:
        disk.parent.mkdir(parents=True, exist_ok=True)
        disk.write_text(json.dumps(found), encoding="utf-8")
    return found


INSIGHT_PROMPT = (
    "You support an EMS crew. From ONLY the captured information below, list the possible causes the receiving "
    "team may need to consider. Return only JSON: "
    '{"causes":[{"name":"short condition name","likelihood":"leading|possible|less likely",'
    '"supports":["captured fact, max 10 words"],"check":["missing information or check, max 10 words"]}]}. '
    "At most 4 causes, most likely first. Never invent findings. Never recommend drugs, doses or a destination. "
    "If nothing clinical has been captured yet, return an empty list.\n\nCaptured:\n"
)
_INSIGHT: dict[str, list] = {}


def insight(lines: list[str]) -> list[dict]:
    if not lines or config.MODEL_PROVIDER == "mock" or not config.model_ready():
        return []
    facts = "\n".join(sorted(set(lines)))
    key = hashlib.sha1(facts.encode()).hexdigest()
    if key not in _INSIGHT:
        data = _ask_json([{"type": "text", "text": INSIGHT_PROMPT + facts}], model=config.TEXT_MODEL)
        causes = []
        for c in (data.get("causes") or [])[:4]:
            if c.get("name"):
                causes.append(
                    {
                        "name": str(c["name"])[:60],
                        "likelihood": c.get("likelihood") if c.get("likelihood") in {"leading", "possible", "less likely"} else "possible",
                        "supports": [str(s)[:90] for s in (c.get("supports") or [])[:3]],
                        "check": [str(s)[:90] for s in (c.get("check") or [])[:3]],
                    }
                )
        _INSIGHT[key] = causes
    return _INSIGHT[key]


COMMAND_PROMPT = (
    "A paramedic speaks to FHOS, their earpiece assistant. Return only JSON "
    '{"intent":"find_hospital|select_hospital|summarise|send|confirm|cancel|update_eta|question",'
    '"need":"stroke|trauma|ct|any","hospital_id":"id or null","minutes":number or null}. '
    "confirm means yes/approved/send it AFTER FHOS asked to confirm. cancel means no/stop/hold. "
    "send means send the information or handover to the hospital. Speech may be English or Hindi.\n"
)
_PENDING: dict = {}
NEEDS = {"stroke": "stroke_ready", "trauma": "trauma"}


def _fits(f: dict, need: str) -> bool:
    s = f.get("simulated_status") or {}
    if s.get("diversion"):
        return False
    if need == "ct":
        return s.get("ct") == "available"
    return bool(s.get(NEEDS[need])) if need in NEEDS else True


def _minutes(f: dict) -> int | None:
    value = (f.get("route") or {}).get("eta_minutes")
    return round(value) if value is not None else None


def _sheet_facts(sheet: dict) -> list[str]:
    return [
        f"{line['label']}: {line['text']}"
        for sec in (sheet or {}).get("sections") or []
        for line in sec.get("lines") or []
        if not line.get("unknown") and line["id"] not in {"destination", "eta"}
    ]


_ASKED: dict = {}


def hear(clip: str, start: float, end: float) -> str:
    """Cached per clip window, so footage commands answer in step with playback."""
    path = scenario.clip_path(clip)
    folder = config.CACHE_DIR / "heard"
    folder.mkdir(parents=True, exist_ok=True)
    key = f"{clip}:{path.stat().st_size}:{start:.2f}:{end:.2f}:{config.MODEL_PROVIDER}"
    disk = folder / f"{hashlib.sha1(key.encode()).hexdigest()}.txt"
    if disk.exists():
        return disk.read_text(encoding="utf-8")
    text = _hear(clip, start, end)
    if text:
        disk.write_text(text, encoding="utf-8")
    return text


def _hear(clip: str, start: float, end: float) -> str:
    """What the medic said in this stretch of the footage audio, without the wake word."""
    from .providers import stt as stt_provider

    path = scenario.clip_path(clip)
    text = ""
    if config.MODEL_PROVIDER == "gemini":
        from . import gemini

        try:
            text = gemini.live_transcribe(path, max(0, start - 0.15), end + 0.15)
        except Exception as exc:  # noqa: BLE001
            print(f"Gemini Live unavailable, using local transcription: {exc.__class__.__name__}: {exc}"[:200])
    if not text:
        result = stt_provider.transcribe_window(path, max(0, start - 0.15), end + 0.15, language="en",
                                                prompt="Hey FHOS, pre-alert the hospital. Confirm.")
        text = (result.get("text") or "").strip()
    return re.sub(r"^\W*(hey|ok|okay)?\W*(f\.?h\.?o\.?s|phos|foss?|force|boss)\b\W*", "", text, flags=re.I) or text


def _line(sheet: dict, line_id: str) -> str:
    for sec in sheet.get("sections") or []:
        for line in sec.get("lines") or []:
            if line["id"] == line_id and not line.get("unknown"):
                return str(line["text"])
    return ""


def _approve_proposed(store, actor) -> None:
    for item in list(store.get()["evidence"]):
        if item.get("status") == "proposed":
            store.review_evidence(item["id"], "approved", actor)


def _prepare(store, actor, case_id, eta: int) -> int:
    _approve_proposed(store, actor)
    number = tools.responder_draft(eta, actor=actor, via="voice")["version"]
    _PENDING[case_id] = number
    return number


def _pre_alert(text: str, actor: dict):
    """The spoken pre-alert exchange: pre-alert, answer the missing time, confirm. None if not part of it."""
    from .store import get_store

    store = get_store()
    state = store.get()
    case_id = f"{state.get('case_id')}:{state.get('session')}"
    low = text.lower()
    facilities = scenario.facilities()

    def reply(intent, message, **extra):
        return {"intent": intent, "reply": message, **extra}

    if _PENDING.get(case_id) and re.match(r"\W*(confirm(ed)?|yes|approved)\b", low):
        number = _PENDING.pop(case_id)
        tools.responder_approve(number, actor=actor, phrase=text, via="voice")
        return reply("confirm", "Sent.", sent=number)

    waiting = _ASKED.get(case_id)
    if waiting and re.search(r"\b(ago|minutes?|hours?|o'?clock|\d{1,2}[:.]\d{2}|unknown)\b", low):
        _ASKED.pop(case_id)
        said = text.strip().rstrip(".")
        item = store.add_evidence({
            "kind": "audio", "label": "Last seen well", "value": said, "observation": f"Last seen well: {said}",
            "unknown": False, "transcript": text, "fields": {"onset": {"value": f"Last seen well {said.lower()}"}},
            "notes": "Spoken by the crew in answer to FHOS",
        })
        store.review_evidence(item["id"], "approved", actor)
        return reply("update", "Added. Confirm to send?", awaiting=_prepare(store, actor, case_id, waiting))

    if not re.search(r"pre.?alert", low):
        return None
    words = set(re.findall(r"[a-z]{4,}", low)) - {"alert", "hospital", "general", "medical"}
    chosen = max(facilities, key=lambda f: len(words & set(re.findall(r"[a-z]{4,}", f["name"].lower()))))
    if not words & set(re.findall(r"[a-z]{4,}", chosen["name"].lower())):
        dest = state.get("destination")
        if not dest:
            return reply("find_hospital", "Which hospital?")
        chosen = next(f for f in facilities if f["id"] == dest["facility_id"])
    store.choose_destination(chosen["id"], actor)
    sheet = store.build_handover_sheet(store.get())
    eta = _minutes(chosen) or 12
    parts = ["Stroke alert." if "stroke" in str(state.get("patient_label")).lower() else "Pre-alert."]
    pressure = re.search(r"(\d{2,3})/(\d{2,3})", _line(sheet, "NIBP"))
    if pressure:
        parts.append(f"Pressure {pressure[1]} over {pressure[2]}.")
    sugar = re.search(r"(?:sugar|glucose)\D{0,25}?(\d{2,3})|(\d{2,3})\D{0,15}?(?:sugar|glucose|blood)", _line(sheet, "FAST"), re.I)
    if sugar:
        parts.append(f"Sugar {sugar[1] or sugar[2]}.")
    if not _line(sheet, "onset"):
        _ASKED[case_id] = eta
        return reply("pre_alert", " ".join(parts + ["When was she last seen well?"]), asking="onset")
    return reply("pre_alert", " ".join(parts + ["Confirm to send?"]), awaiting=_prepare(store, actor, case_id, eta))


def _history() -> str:
    """The patient's record from the (synthetic) FHIR bundle, never from the camera."""
    found: dict[str, list[str]] = {}
    for entry in scenario.patient_bundle().get("entry") or []:
        resource = entry.get("resource") or {}
        concept = resource.get("code") or resource.get("medicationCodeableConcept") or {}
        name = re.sub(r"\s*\([^)]*\)", "", str(concept.get("text") or "")).strip()
        label = {"Condition": "Conditions", "MedicationStatement": "Medications", "AllergyIntolerance": "Allergies"}.get(
            resource.get("resourceType")
        )
        if label and name:
            found.setdefault(label, []).append(name)
    if not found:
        return "No patient record on file."
    return "On record. " + " ".join(f"{label}: {', '.join(names)}." for label, names in found.items())


def command(text: str, actor: dict) -> dict:
    """Voice/typed command from the crew. Sending always needs a spoken confirmation after a read-back."""
    from .store import get_store

    if re.search(r"history|allerg|medication|on record|blood thinner|anticoag|इतिहास|दवा", text, re.I):
        return {"intent": "history", "reply": _history()}
    from . import command as center

    spoken = center.medic_reply(text, actor) or _pre_alert(text, actor)
    if spoken:
        return spoken
    store = get_store()
    state = store.get()
    facilities = center.facilities()
    listing = "; ".join(f"{f['id']} = {f['name']}" for f in facilities)
    run_id = f"{state.get('case_id')}:{state.get('session')}"
    pending = _PENDING.get(run_id)
    context = f"Hospitals: {listing}\nAwaiting send confirmation: {'yes' if pending else 'no'}\nParamedic said: {text}"
    data = _ask_json([{"type": "text", "text": COMMAND_PROMPT + context}], model=config.TEXT_MODEL)
    intent = data.get("intent") or "question"
    dest = state.get("destination")
    sheet = store.build_handover_sheet(state)

    def reply(message, **extra):
        return {"intent": intent, "reply": message, **extra}

    if intent == "find_hospital":
        need = data.get("need") or "any"
        matches = sorted((f for f in facilities if _fits(f, need)), key=lambda f: _minutes(f) or 999)[:3]
        if not matches:
            return reply("No listed hospital meets that right now.", options=[])
        best = matches[0]
        kind = {"stroke": "stroke-ready", "trauma": "trauma", "ct": "CT-available"}.get(need, "open")
        beds = (best.get("simulated_status") or {}).get("ed_beds")
        return reply(
            f"Nearest {kind} hospital is {best['name']}, about {_minutes(best)} minutes, {beds} ED beds reported. "
            "Say select, or name another.",
            options=[
                {"id": f["id"], "name": f["name"], "minutes": _minutes(f), "status": f.get("simulated_status")}
                for f in matches
            ],
        )
    if intent == "select_hospital":
        chosen = next((f for f in facilities if f["id"] == data.get("hospital_id")), None)
        if chosen is None:
            return reply("Which hospital? Say its name.")
        store.choose_destination(chosen["id"], actor)
        return reply(f"{chosen['short']} selected.", selected=chosen["id"])
    if intent == "summarise":
        facts = _sheet_facts(sheet)
        if not facts:
            return reply("Nothing captured yet.")
        try:
            data = _ask_json(
            [{"type": "text", "text": "Speak a handover summary for a paramedic's earpiece in under 55 words, "
              "plain sentences, only these facts, no advice. Return JSON {\"summary\":\"...\"}.\n" + "\n".join(facts)}],
            model=config.TEXT_MODEL,
            )
        except RuntimeError:
            data = {}  # read the captured lines as they are
        return reply(str(data.get("summary") or ". ".join(facts))[:500])
    if intent in {"send", "update_eta"}:
        if not dest:
            return reply("No hospital selected. Ask me to find one first.")
        facility = scenario.facility(dest["facility_id"])
        listed = next((f for f in facilities if f["id"] == dest["facility_id"]), facility)
        eta = int(data.get("minutes") or _minutes(listed) or 12)
        for item in list(state["evidence"]):
            if item.get("status") == "proposed":
                store.review_evidence(item["id"], "approved", actor)
        version = tools.responder_draft(eta, actor=actor, via="voice")
        number = version["version"]
        _PENDING[run_id] = number
        unknown = [
            line["label"] for sec in sheet.get("sections") or [] for line in sec.get("lines") or []
            if line.get("unknown") and line["id"] not in {"destination", "eta"}
        ]
        gaps = f" Still unknown: {', '.join(unknown[:3])}." if unknown else ""
        return reply(f"Ready for {facility['short']}, ETA {eta} minutes.{gaps} Say confirm to send.", awaiting=number)
    if intent == "confirm":
        if not pending:
            return reply("There is nothing waiting to be sent.")
        tools.responder_approve(pending, actor=actor, phrase=text, via="voice")
        _PENDING.pop(run_id, None)
        return reply(f"Sent to {scenario.facility(dest['facility_id'])['short']}. I will tell you when they acknowledge.", sent=pending)
    if intent == "cancel":
        _PENDING.pop(run_id, None)
        return reply("Held. Nothing was sent.")
    return {"intent": "question", "reply": None}
