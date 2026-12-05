"""Composite simulated readings onto the blank monitor in crash-4 and build the final footage.

Writes data/footage/final/{main,alternate,unreadable,street-normal}.mp4.
main = arrival + care + transfer + ambulance (before the change, then after it).
"""
import json
import subprocess
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "footage"
OUT = SRC / "final"
TMP = OUT / "_tmp"
QUAD = np.float32([[773, 143], [1083, 134], [1077, 332], [776, 318]])  # screen in frame 0
W, H = 620, 380


def screen(value, t, obscured):
    """Multi-parameter monitor. `value` is SpO2; other vitals follow earlier (>92) or later state."""
    img = np.zeros((H, W, 3), np.uint8)
    img[:] = (22, 14, 8)
    green, cyan, yellow, white = (90, 235, 90), (230, 220, 70), (60, 215, 245), (235, 235, 235)
    grey, red = (150, 140, 130), (50, 50, 220)
    later = value == 92
    hr, nibp, mean, rr = (108, "108/70", 83, 26) if later else (90, "120/80", 93, 22)
    beat = int(t * 1.5) % 2

    def text(s, x, y, size, colour, bold=2):
        cv2.putText(img, s, (x, y), cv2.FONT_HERSHEY_DUPLEX, size, colour, bold, cv2.LINE_AA)

    cv2.rectangle(img, (0, 0), (W, 30), (60, 40, 25), -1)
    text("BED A1  ADULT", 8, 22, 0.55, white, 1)
    text(f"09:{52 + int(t // 20):02d}:{int(t * 3) % 60:02d}", 400, 22, 0.55, white, 1)
    text("BATT 78%", 520, 22, 0.5, white, 1)
    if later:
        cv2.rectangle(img, (180, 3), (390, 27), red if beat else (30, 30, 130), -1)
        text("SpO2 LOW", 232, 22, 0.6, white, 1)
    xs = np.arange(6, 386, 2)
    u = xs / 110.0 - t * (hr / 75.0)
    p = u % 1.0
    ecg = (0.12 * np.exp(-((p - 0.18) / 0.035) ** 2) - 0.18 * np.exp(-((p - 0.36) / 0.012) ** 2)
           + np.exp(-((p - 0.40) / 0.014) ** 2) - 0.25 * np.exp(-((p - 0.44) / 0.014) ** 2)
           + 0.22 * np.exp(-((p - 0.66) / 0.06) ** 2))
    pleth = np.exp(-((p - 0.35) / 0.12) ** 2) + 0.45 * np.exp(-((p - 0.62) / 0.10) ** 2)
    resp = 0.5 + 0.5 * np.sin(2 * np.pi * (xs / 260.0 - t * rr / 60.0))
    for label, wave, base, amp, colour in [("II  x1  ECG", ecg, 135, 70, green),
                                           ("PLETH", pleth, 245, 62, cyan), ("RESP", resp, 350, 55, yellow)]:
        text(label, 8, base - amp - 8, 0.45, colour, 1)
        cv2.polylines(img, [np.int32(np.c_[xs, base - amp * wave])], False, colour, 2, cv2.LINE_AA)
    cv2.line(img, (394, 30), (394, H), (70, 60, 50), 1)
    for y in (122, 222, 306):
        cv2.line(img, (394, y), (W, y), (70, 60, 50), 1)
    text("HR bpm", 404, 50, 0.5, green, 1)
    text(str(hr), 450, 110, 2.1, green, 4)
    text("SpO2 %", 404, 144, 0.5, cyan, 1)
    text(str(value), 466, 211, 2.5, cyan, 5)
    text("NIBP mmHg", 404, 242, 0.5, white, 1)
    text(nibp, 420, 280, 1.15, white, 2)
    text(f"({mean})", 480, 300, 0.5, grey, 1)
    text("RR /min", 404, 326, 0.45, yellow, 1)
    text(str(rr), 410, 368, 1.2, yellow, 2)
    text("TEMP C", 520, 326, 0.45, white, 1)
    text("36.8", 520, 366, 0.9, white, 2)
    if obscured:  # glare over the SpO2 digits only; other vitals stay readable
        patch = cv2.GaussianBlur(img[150:220, 440:612], (0, 0), 22)
        img[150:220, 440:612] = cv2.addWeighted(patch, 0.4, np.full_like(patch, 235), 0.6, 0)
    return img


def frames(path):
    cap = cv2.VideoCapture(str(path))
    fps = cap.get(cv2.CAP_PROP_FPS)
    out = []
    while True:
        ok, f = cap.read()
        if not ok:
            return out, fps
        out.append(f)


def track(clip):
    """Screen quad per frame, tracked from frame 0 on the monitor housing (not the screen)."""
    first = cv2.cvtColor(clip[0], cv2.COLOR_BGR2GRAY)
    mask = np.zeros(first.shape, np.uint8)
    cv2.rectangle(mask, (750, 112), (1118, 378), 255, -1)
    cv2.fillConvexPoly(mask, np.int32(QUAD), 0)
    p0 = cv2.goodFeaturesToTrack(first, 200, 0.01, 5, mask=mask)
    quads = []
    last = QUAD
    for f in clip:
        g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
        p1, st, _ = cv2.calcOpticalFlowPyrLK(first, g, p0, None, winSize=(31, 31), maxLevel=3)
        good = st.ravel() == 1
        m, _ = cv2.estimateAffinePartial2D(p0[good], p1[good])
        if m is not None:
            last = cv2.transform(QUAD[None], m)[0]
        quads.append(last)
    return quads


def overlay(clip, quads, value, obscured, start, fps):
    src = np.float32([[0, 0], [W, 0], [W, H], [0, H]])
    out = []
    for i, (f, q) in enumerate(zip(clip, quads)):
        m = cv2.getPerspectiveTransform(src, np.float32(q))
        size = (f.shape[1], f.shape[0])
        warped = cv2.warpPerspective(screen(value, start + i / fps, obscured), m, size)
        alpha = cv2.warpPerspective(np.full((H, W), 255, np.uint8), m, size)
        alpha = (cv2.GaussianBlur(alpha, (3, 3), 0) / 255.0)[..., None]
        out.append((f * (1 - alpha) + warped * alpha).astype(np.uint8))
    return out


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True)


def main():
    TMP.mkdir(parents=True, exist_ok=True)
    clip, fps = frames(SRC / "crash-4-ambulance.mp4")
    quads = track(clip)
    dur = len(clip) / fps
    for name, before, obscured in [("main", 96, False), ("alternate", 94, False), ("unreadable", 96, True)]:
        raw = TMP / f"{name}-amb.mp4"
        writer = cv2.VideoWriter(str(raw), cv2.VideoWriter_fourcc(*"mp4v"), fps, (1280, 720))
        for f in overlay(clip, quads, before, obscured, 0, fps):
            writer.write(f)
        # second half: same shot reversed (seamless), with the later reading
        for f in overlay(clip[::-1], quads[::-1], 92, False, dur, fps):
            writer.write(f)
        writer.release()
        amb = TMP / f"{name}-amb-av.mp4"
        ffmpeg("-i", raw, "-i", SRC / "crash-4-ambulance.mp4", "-filter_complex",
               "[1:a]asplit[a][b];[a][b]concat=n=2:v=0:a=1[aud]", "-map", "0:v", "-map", "[aud]",
               "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", amb)
        parts = [SRC / f"crash-{n}.mp4" for n in ("1-arrival", "2-care", "3-transfer")] + [amb]
        inputs = [x for p in parts for x in ("-i", p)]
        graph = "".join(f"[{i}:v]fps=24,scale=1280:720,setsar=1[v{i}];[{i}:a]aresample=48000[a{i}];" for i in range(4))
        graph += "".join(f"[v{i}][a{i}]" for i in range(4)) + "concat=n=4:v=1:a=1[v][a]"
        ffmpeg(*inputs, "-filter_complex", graph, "-map", "[v]", "-map", "[a]", "-c:v", "libx264",
               "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart", OUT / f"{name}.mp4")
    ffmpeg("-i", SRC / "street-normal.mp4", "-c", "copy", OUT / "street-normal.mp4")
    (OUT / "manifest.json").write_text(json.dumps({
        "label": "AI-generated footage (Google Veo 3.1 Fast); simulated monitor composited",
        "chapters": {"arrival": 0, "care": 8, "transfer": 16, "ambulance": 24},
        "clips": ["main.mp4", "alternate.mp4", "unreadable.mp4", "street-normal.mp4"],
    }, indent=2), encoding="utf-8")
    for p in TMP.iterdir():
        p.unlink()
    TMP.rmdir()


if __name__ == "__main__":
    main()
