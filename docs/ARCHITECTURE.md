# Code map

FirstHandOS is one FastAPI service (`server/`) with a React console (`frontend/`). A separate read-only agent (`deploy/agent_engine/`) serves Gemini Enterprise.

## Follow one handover

1. `frontend/src/pages/Console.jsx` plays the footage and shows boxes, speech, readings and the report.
2. `server/live.py` supplies tracked boxes, timed speech and facts, and handles spoken commands such as "pre-alert".
3. `server/store.py` holds the incident. `prepare` freezes a numbered draft; `approve` sends only the latest draft; acknowledgment names one version.
4. `frontend/src/pages/Hospital.jsx` accepts that version and marks the bay ready.
5. `server/command.py` handles diversion: suggest, dispatch approval, medic confirmation, new pre-alert.

## Server modules

| Module | Job |
|---|---|
| `main.py` | HTTP routes, server-sent events, static files |
| `store.py` | Case state and its safety rules (SQLite, `BEGIN IMMEDIATE`) |
| `live.py` | Footage analysis, voice commands, possible causes |
| `command.py` | Hospital diversion, reroute and crew channel |
| `uploads.py` | A visitor's own clip: one Gemini request, nothing kept |
| `gemini.py`, `clients.py` | Gemini and Live API clients |
| `model_calls.py`, `vision.py` | Frame and monitor reading |
| `providers/stt.py` | Speech-to-text with word timestamps |
| `tools.py`, `agent_runner.py`, `instructions.py` | Google ADK agent and the tools it shares with the routes |
| `auth.py`, `cases.py`, `limits.py` | Sign-in, a separate case per visitor, usage caps |
| `cloud.py` | Firestore and Cloud Storage copies |
| `scenario.py`, `incidents.py` | Sample staff, hospitals and incidents |
| `gps.py` | Latest phone position |
| `config.py`, `models.py`, `errors.py`, `cost.py` | Settings, request bodies, errors, token counts |

## Design decisions

- **A person approves.** Models propose; sending and rerouting need an explicit yes, enforced in `store.py` and `command.py`.
- **Versions, not edits.** A sent report is immutable, so "acknowledged" always refers to known content.
- **Same rules for voice and clicks.** Spoken commands, the agent and HTTP routes go through the same store.
- **Unknown is a value.** Missing facts are reported as Unknown instead of being inferred.

## Tests

`tests/test_store.py` (versions and approvals), `test_command.py` (reroute), `test_guest.py` (isolation), `test_auth.py`, `test_upload.py`, `test_api.py`, `test_chief.py`, `test_overnight.py`.
