# Demo scenario: suspected stroke (Virginia Beach)

Basis: dramatised EMS response for a woman collapsed at a roadside in Virginia Beach, USA. Suspected stroke. Units and hospital capacity are simulated. Diagnosis and destination stay with the care team.

## Footage
- Primary: `data/footage/stroke/main.mp4` (~35 s), driven by `data/footage/stroke/manifest.json`.
- 0–5 s: AI-generated roadside arrival (Veo). On-screen label: **AI-generated**.
- 5–35 s: EgoEMS real simulated-exercise chest-cam (ambulance, real crew speech). Label: **EgoEMS (UVA-DSA) - CC BY-SA 4.0 - cropped**. See `data/footage/egoems/ATTRIBUTION.md`.
- No drawn monitor overlay on this footage.
- Old crash footage in `data/footage/final/` stays on disk but out of the UI.
- Negative control: `street-normal.mp4` must not activate the unit.

## Facts rule
Every fact comes from what the models actually see/hear at runtime. Transcribe real audio. Unseen/unheard = Unknown. Onset time Unknown. Do not invent a bystander statement (the roadside clip has none). Never hardcode sugar, stroke screens, destination, 12-lead, lights, or vitals as expected values in prompts.

## Receiving hospital (demo default when crew chooses)
Virginia Beach General Hospital (simulated capacity). Other nearby hospitals remain selectable.
