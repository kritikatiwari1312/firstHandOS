# FirstHandOS

**Both hands on the patient. The ER already knows.**

An ambulance body camera feed becomes a handover report as the crew works: what was said, what the camera saw and what the monitor showed, each linked to its moment in the footage. The crew approves a numbered version, the receiving hospital acknowledges that version, and a nurse marks the bay ready. Medical and destination decisions stay with the care team.

Built for Build with Google Gemini (PS02). Live: https://firsthandos-326060179175.us-central1.run.app

- **See it run live:** a private copy of the recorded stroke case, no account needed.
- **Your own recording:** sign in with Google, upload a clip or record with your webcam (up to 60 s). Optionally use your own Gemini key, which is used for that request only.

![Architecture](demo/architecture.svg)

## Safety rules in the code
- A report is prepared as a draft and sent only when the crew approves that version. Approving a replaced draft is refused.
- A late acknowledgment of an older version is rejected; the newer one stays pending.
- Anything not heard or legibly seen stays Unknown.

## One command

```bash
python scripts/run.py
```

Opens `http://127.0.0.1:8000` (API + built React console).

- Command `/` · Console `/console` · Hospital `/hospital` · Dispatch `/dispatch` · Your own recording `/own`
- Requires Python 3.11, Node and `ffmpeg`: `pip install -r requirements.txt`, then `npm install` in `frontend/`.

Copy `.env.example` → `.env`, set `VERTEX_PROJECT` and sign in with `gcloud auth login`. For UI-only runs, set `MODEL_PROVIDER=mock`.

## Dev

```bash
# API
python -m uvicorn server.main:app --host 127.0.0.1 --port 8000

# Frontend (proxy to API)
cd frontend && npm run dev
```

## Tests

```bash
python -m pytest
```

Unit/API tests use `MODEL_PROVIDER=mock` and make no model calls.

## Demo data and credits
Everything shown is a demonstration: no real patient, hospital, unit or capacity data.
- Patients, units, hospital capacity, beds and diversion status are simulated.
- Stroke incident footage `data/footage/stroke/final.mp4`: 0-5 s AI-generated (Google Veo); 5-35 s EgoEMS simulated exercise, UVA-DSA, https://uva-dsa.github.io/EgoEMS/ , CC BY-SA 4.0, cropped to one view (https://creativecommons.org/licenses/by-sa/4.0/); 35-46 s AI-generated (Google Veo) with a drawn monitor display. The edited video is shared under CC BY-SA 4.0.

## Console: how the live layer works
- Say "Hey FHOS" (pronounced "phos") with the earpiece on, in Chrome or Edge, or type the same command. Chrome's speech recognition sends microphone audio to Google.
- Video boxes and camera observations come from the vision model reading frames of the prerecorded clip ahead of playback, tracked between frames with optical flow, and cached in `data/cache/tracks/`. Speech appears from word-timed Whisper output, also cached.
- "Possible causes" is a model suggestion from captured facts, for the clinician. It is not a diagnosis.
- Hospital beds, CT and readiness values are sample data.
- The last 16 s of the stroke video are AI-generated (Google Veo) with a drawn monitor. The medic and FHOS voices in it are synthetic (ElevenLabs stock voices). The app transcribes the medic's lines from the footage audio and acts on them; FHOS's spoken replies are pre-rendered.

## Models
The app runs on Gemini on the Gemini Enterprise Agent Platform (`MODEL_PROVIDER=gemini`, project `autoreivs-app`): `gemini-3.5-flash` for vision and text, and the Gemini Live API (`gemini-live-2.5-flash-native-audio`) for the medic's spoken commands in the footage. Footage results are cached after the first run. Crew speech word timings come from local Whisper. Browser microphone input uses the browser's speech recognition.

## Ambulance tracking
By default the tracker plays a cached road route back in 90 seconds. When a phone is sharing its location from `/gps` (HTTPS or localhost), the tracker shows that position, labelled "Live GPS", with a straight-line distance.

## Sign-in
Set `DEMO_USER` / `DEMO_PASSWORD` for the test account (it starts a fresh demo run), and/or `GOOGLE_CLIENT_ID` with `ALLOWED_EMAILS` for Google sign-in. With none set, sign-in is off.

## Google Cloud
- Cloud Run: `bash deploy/stage.sh <folder>`, then `gcloud run deploy firsthandos --source <folder>`.
- Firestore holds the case state and Cloud Storage holds each sent report (`FIRESTORE_DATABASE`, `GCS_BUCKET`). The app does not yet restore a case from them after a restart.
- Agent Runtime: `deploy/agent_engine/deploy.py` deploys a read-only operations agent that answers from the hosted app.

## Licence
Code: MIT (`LICENSE`). Footage in `data/footage/`: CC BY-SA 4.0 as described above. Other components: `ThirdPartyNotice.md`.
