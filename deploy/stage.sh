#!/usr/bin/env bash
# Copies only what the hosted app needs into a staging folder. No .env, no source footage.
set -e
cd "$(dirname "$0")/.."
OUT=${1:?staging folder}
rm -rf "$OUT"; mkdir -p "$OUT/data/footage/stroke" "$OUT/data/cache" "$OUT/frontend"
cp -r server scenario "$OUT/"
[ -d media/audio ] && mkdir -p "$OUT/media" && cp -r media/audio "$OUT/media/"
cp -r frontend/dist "$OUT/frontend/"
cp -r data/geo data/incidents data/voice data/runtime data/active_incident.txt "$OUT/data/"
cp -r data/cache/tracks data/cache/heard data/cache/reads data/cache/speech_fields data/cache/transcripts data/cache/activation data/cache/facts data/cache/calls "$OUT/data/cache/"
mkdir -p "$OUT/data/sources"; cp data/sources/MANIFEST.json data/sources/bidmc_01_* "$OUT/data/sources/"
cp data/footage/stroke/{final.mp4,street-normal.mp4,manifest.json} "$OUT/data/footage/stroke/"
cp deploy/Dockerfile deploy/requirements-cloud.txt "$OUT/"
find "$OUT" -name __pycache__ -type d -exec rm -rf {} +
