"""Degrade data/footage/stroke/main.mp4 -> main-noisy.mp4 (no monitor overlay glitch)."""
from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "footage" / "stroke" / "main.mp4"
OUT = ROOT / "data" / "footage" / "stroke" / "main-noisy.mp4"
SIREN = ROOT / "data" / "sources" / "Whelen.ogg"
TMP = ROOT / "data" / "cache" / "stroke-noisy"
TMP.mkdir(parents=True, exist_ok=True)


def ffmpeg(args: list[str]) -> None:
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args], check=True)


def main() -> None:
    if not SRC.exists():
        raise SystemExit(f"missing {SRC}")
    raw = TMP / "raw.mp4"
    # Camera shake / blur / grain + optional siren bed
    vf = (
        "crop=in_w-20:in_h-20:10+4*sin(n/7):10+3*cos(n/11),"
        "scale=1280:720,"
        "eq=contrast=1.05:brightness=0.02,"
        "noise=alls=12:allf=t,"
        "gblur=sigma=0.6"
    )
    ffmpeg(["-i", str(SRC), "-vf", vf, "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-c:a", "copy", str(raw)])
    if SIREN.exists():
        # Duck siren under dialogue; keep length of video
        ffmpeg([
            "-i", str(raw), "-i", str(SIREN),
            "-filter_complex",
            "[1:a]volume=0.35,aloop=loop=-1:size=2e+09[s];"
            "[0:a][s]amix=inputs=2:duration=first:dropout_transition=2[a]",
            "-map", "0:v", "-map", "[a]",
            "-c:v", "copy", "-c:a", "aac", "-shortest", str(OUT),
        ])
    else:
        OUT.write_bytes(raw.read_bytes())
    print("wrote", OUT, "bytes", OUT.stat().st_size)


if __name__ == "__main__":
    main()
