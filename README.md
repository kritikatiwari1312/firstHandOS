<p align="center"><img src="docs/img/hero.png" alt="FirstHandOS: both hands on the patient, the ER already knows" width="100%"></p>

<p align="center">
<img src="https://img.shields.io/badge/Gemini-3.5%20Flash%20%2B%20Live%20API-8E75B2?logo=googlegemini&logoColor=white" alt="Gemini 3.5 Flash and Live API">
<img src="https://img.shields.io/badge/Gemini%20Enterprise-ADK%20agent-4285F4?logo=google&logoColor=white" alt="Gemini Enterprise">
<img src="https://img.shields.io/badge/Cloud%20Run-FastAPI%20%2B%20React-4285F4?logo=googlecloud&logoColor=white" alt="Cloud Run">
<img src="https://img.shields.io/badge/Licence-MIT-green" alt="MIT">
</p>

**The person who knows the most has no hands free to say it.**

FirstHandOS turns an ambulance body camera and the medic's voice into an approved hospital handover. It records what was said, what the camera saw and what the monitor showed while the crew works, sends nothing until a person says yes, and tracks which version the hospital accepted. Built for Build with Google Gemini (PS02: Voice-Driven Agentic Workflow Automation).

## Try it

**Marketing landing (local):** see [`landing/`](landing/) — `cd landing && npm install && npm run dev`


**Live: [firsthandos-326060179175.us-central1.run.app](https://firsthandos-326060179175.us-central1.run.app)**

- **See it run live:** a private copy of a recorded stroke case. No account needed.
- **Bring your own recording:** sign in with Google, then upload a clip or record on your webcam (up to 60 s). You can use your own Gemini key; it serves that one request and is not saved.

Use desktop Chrome or Edge. Do not upload real patient footage.

## Three spoken sentences

> **Medic:** "Pre-alert Virginia Beach General."\
> **FHOS:** Stroke alert. Pressure 178 over 102. Sugar 117. When was she last seen well?\
> **Medic:** "One hour ago."\
> **FHOS:** Added. Confirm to send?\
> **Medic:** "Confirm."\
> **FHOS:** Sent.

No forms, no typing, no phone call.

## Why it matters

| | |
|---|---|
| **It sees** | Reads the scene and the monitor from the camera, so nobody reads numbers aloud |
| **It listens** | Pulls clinical facts out of ordinary crew talk |
| **It asks** | Notices what is missing, such as when the patient was last seen well |
| **It proves** | Facts link back to their moment; anything not captured stays Unknown |
| **It waits** | Nothing is sent and nobody is rerouted until a person approves |
| **It adapts** | Hospital on diversion? It suggests another, says why and re-alerts after approval |

## See it work

### The report writes itself

<img src="docs/img/console.jpg" alt="Crew console with camera, live record and patient report" width="100%">

| At the scene | On the monitor |
|---|---|
| <img src="docs/img/scene.jpg" alt="Body camera view of the patient"> | <img src="docs/img/monitor.jpg" alt="Patient monitor in the ambulance"> |

*Stroke case: a simulated exercise with AI-generated opening and closing segments. See [credits](#data-and-credits).*

### The hospital gets it before the doors open

<p align="center"><img src="docs/img/alert.jpg" alt="Incoming patient alert at the receiving hospital" width="520"></p>

<p align="center"><img src="docs/img/handover-flow.png" alt="Handover flow: capture, draft, approve, acknowledge, bay ready" width="100%"></p>

In words: facts are captured with their moment, frozen into a numbered draft, sent only when the crew approves that draft, acknowledged by the hospital for that exact version, and followed by a separate bay-ready task for the nurse.

### Plans change, people still decide

<img src="docs/img/reroute.jpg" alt="Command center with a suggested reroute" width="100%">

<p align="center"><img src="docs/img/reroute-flow.png" alt="Reroute flow: diversion, suggestion, dispatch approval, medic confirmation, new pre-alert" width="100%"></p>

### Ask Gemini Enterprise

Hospital and dispatch staff ask in plain words, for example "Why is MED-7 going to a different hospital?". A read-only Google ADK agent on Agent Runtime answers from the live case.

<img src="docs/img/enterprise.jpg" alt="FirstHandOS operations agent answering inside Gemini Enterprise" width="100%">

*Waiting time is cut from this capture.*

### Your own recording

<img src="docs/img/own.jpg" alt="An uploaded clip analysed into a draft report" width="100%">

One Gemini request over the clip's sound and sampled frames builds the same kind of report. It is marked as a draft and never sent.

## Architecture

<img src="docs/img/architecture.jpg" alt="Architecture: body camera, voice and GPS to Gemini, FirstHandOS on Cloud Run, then crew, dispatch and hospital" width="100%">

| Piece | Job |
|---|---|
| Gemini 3.5 Flash | Reads scene and monitor frames, extracts speech facts, suggests causes and reroutes |
| Gemini Live API | Hears the medic's spoken commands in the footage |
| Google ADK, Agent Runtime, Gemini Enterprise | Read-only operations agent for staff |
| Cloud Run, FastAPI, React | The app, with server-sent events for live screens |
| SQLite, Firestore, Cloud Storage | Locked case state, a mirrored copy and each sent report |
| Whisper | Word timings for captions |
| MapLibre, OpenStreetMap | Map and road routes |

## The guarantees

| Guarantee | Enforced in | Exercised by |
|---|---|---|
| Only the latest draft can be approved; a replaced one is refused | [`server/store.py`](server/store.py) `approve` | [`tests/test_store.py`](tests/test_store.py) |
| A late acknowledgment of an old version leaves the newer one pending | [`server/store.py`](server/store.py) | [`tests/test_store.py`](tests/test_store.py) |
| Retries do not create duplicates | [`server/store.py`](server/store.py) | [`tests/test_store.py`](tests/test_store.py) |
| Unknown stays unknown | [`server/store.py`](server/store.py) | [`tests/test_store.py`](tests/test_store.py) |
| A reroute needs dispatch approval, then the medic's confirmation | [`server/command.py`](server/command.py) | [`tests/test_command.py`](tests/test_command.py) |
| Each visitor gets a separate case | [`server/auth.py`](server/auth.py), [`server/cases.py`](server/cases.py) | [`tests/test_guest.py`](tests/test_guest.py) |
| Guests cannot upload | [`server/uploads.py`](server/uploads.py) | [`tests/test_upload.py`](tests/test_upload.py) |

The version lock is a single-process SQLite transaction (`BEGIN IMMEDIATE`), not a distributed commit.

## What it costs

One 45-second clip analysed through the upload path used 14,795 input and 1,516 output tokens: about **$0.036** at the Gemini 3.5 Flash global list price read on 5 December 2026. At the same rate a 20-minute incident would be about $0.96 (an extrapolation). Live API voice, hosting, storage, maps, devices and connectivity are not included.

## Run it

Requirements: Python 3.11, Node and `ffmpeg`, plus a Google Cloud project with the Gemini API on the Agent Platform enabled.

```bash
pip install -r requirements.txt
npm install --prefix frontend
cp .env.example .env      # set VERTEX_PROJECT, then: gcloud auth login
python scripts/run.py     # http://127.0.0.1:8000
```

Set `MODEL_PROVIDER=mock` for UI-only runs without model calls.

```bash
python -m pytest          # 25 tests, no model calls
```

| Screen | Path |
|---|---|
| Command center | `/` |
| Crew console | `/console` |
| Receiving hospital | `/hospital` |
| Dispatch | `/dispatch` |
| Your own recording | `/own` |
| Share phone GPS | `/gps` |

**Console.** Say "Hey FHOS" (pronounced "phos") with the earpiece on, or type the command. Chrome's speech recognition sends microphone audio to Google.

**Sign-in.** Set `DEMO_USER` / `DEMO_PASSWORD`, and/or `GOOGLE_CLIENT_ID` with `ALLOWED_EMAILS`. With none set, sign-in is off.

**Deploy.** `bash deploy/stage.sh <folder>`, then `gcloud run deploy firsthandos --source <folder>`. Set `FIRESTORE_DATABASE` and `GCS_BUCKET` for the mirrored copies. The operations agent deploys with `deploy/agent_engine/deploy.py`.

## Scope today

- A prototype, not clinically validated. Care and destination decisions stay with the care team; "Possible causes" is a suggestion, not a diagnosis.
- The recorded walkthrough analyses prerecorded footage and replays cached Gemini results after the first run.
- Patients, units, beds, capacity and diversion are synthetic. Hospital and dispatch systems are not connected.
- Without a shared phone location, the ambulance plays back a cached road route. Phone GPS has not been tested on the road.
- The app does not yet restore a case from Firestore after a restart.
- Speech under sirens had one consistency check (a Hindi line gave the same words in six noise mixes); accuracy and Hinglish are not scored.

## Data and credits

- `data/footage/stroke/final.mp4`: 0-5 s AI-generated (Google Veo); 5-35 s EgoEMS simulated exercise, UVA-DSA, https://uva-dsa.github.io/EgoEMS/, CC BY-SA 4.0, cropped to one view; 35-46 s AI-generated (Google Veo) with a drawn monitor. The edited video, and the pictures of it in `docs/img/`, are shared under CC BY-SA 4.0.
- The medic and FHOS voices in that clip are synthetic (ElevenLabs stock voices). FHOS's spoken replies are pre-rendered.

## Licence

Code: [MIT](LICENSE). Footage: CC BY-SA 4.0 as above. Other notices: [ThirdPartyNotice.md](ThirdPartyNotice.md).
