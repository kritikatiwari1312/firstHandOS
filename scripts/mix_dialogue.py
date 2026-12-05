"""Join the en-route clips to the stroke footage and mix in the medic / FHOS exchange.

The scene audio is pushed down while they talk. "Sam has acknowledged" is deliberately not mixed in:
the console plays it only after the hospital really acknowledges.
"""
import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STROKE = ROOT / "data" / "footage" / "stroke"
ENROUTE = ROOT / "data" / "footage" / "veo-enroute"
VOICE = ROOT / "data" / "voice"
BASE = STROKE / "_unused" / "final-46s.mp4"
START = 41.3

if not BASE.exists():
    BASE.parent.mkdir(exist_ok=True)
    shutil.copy2(STROKE / "final.mp4", BASE)
    shutil.copy2(STROKE / "manifest.json", BASE.with_name("manifest-46s.json"))


def length(path):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)]))


lines = [l for l in json.loads((VOICE / "lines.json").read_text()) if "acknowledged" not in l["text"]]
t, cues = START, []
for line in lines:
    d = length(VOICE / line["file"])
    cues.append({"t": round(t, 2), "end": round(t + d, 2), "speaker": line["speaker"], "text": line["text"], "file": line["file"]})
    t += d + 0.25
total = 59.0
assert cues[-1]["end"] < total, cues[-1]

inputs = ["-i", str(BASE), "-i", str(ENROUTE / "clip1_monitor.mp4"), "-i", str(ENROUTE / "clip2_monitor.mp4")]
for c in cues:
    inputs += ["-i", str(VOICE / c["file"])]
fmt = "aresample=48000,aformat=channel_layouts=stereo"
duck = f"volume=0.18:enable='between(t,{START - 0.3},{cues[-1]['end'] + 0.2})'"
graph = [
    "[0:v]trim=0:43,setpts=PTS-STARTPTS,fps=30,setsar=1[v0];[1:v]fps=30,setsar=1[v1];[2:v]fps=30,setsar=1[v2]",
    f"[0:a]atrim=0:43,asetpts=PTS-STARTPTS,{fmt}[a0];[1:a]{fmt}[a1];[2:a]{fmt}[a2]",
    "[v0][a0][v1][a1][v2][a2]concat=n=3:v=1:a=1[v][scene]",
    f"[scene]{duck}[bed]",
]
for i, c in enumerate(cues):
    # The medic is in a moving ambulance; FHOS is a clean earpiece voice.
    tone = "highpass=f=140,lowpass=f=6000,aecho=0.8:0.6:18:0.18," if c["speaker"] == "medic" else "highpass=f=200,lowpass=f=7500,"
    ms = int(c["t"] * 1000)
    graph.append(f"[{i + 3}:a]{tone}loudnorm=I=-15:TP=-2,{fmt},adelay={ms}|{ms}[s{i}]")
graph.append("[bed]" + "".join(f"[s{i}]" for i in range(len(cues))) + f"amix=inputs={len(cues) + 1}:normalize=0:duration=first,alimiter=limit=0.95[a]")
out = STROKE / "_mixed.mp4"
subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(graph), "-map", "[v]", "-map", "[a]",
                "-t", str(total), "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac",
                "-movflags", "+faststart", str(out)], check=True)
out.replace(STROKE / "final.mp4")

manifest = json.loads((STROKE / "manifest.json").read_text(encoding="utf-8"))
manifest["duration_seconds"] = total
clip = manifest["clips"]["final.mp4"]
clip["monitor_window"] = {"start": 35.0, "end": total}
clip["source_segments"][-1] = {"start": 35, "end": total, "label": "AI-generated · simulated monitor composited · synthetic voices",
                               "generator": "Google Veo + composite + ElevenLabs"}
clip["dialogue"] = [{k: c[k] for k in ("t", "end", "speaker", "text")} for c in cues]
(STROKE / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
(ROOT / "data" / "voice" / "ack.mp3").write_bytes((VOICE / "07-fhos.mp3").read_bytes())
print(json.dumps(cues, indent=1))
