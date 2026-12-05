"""Draw the simulated monitor onto the en-route clip and join it to the end of the stroke footage for review."""
import subprocess
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / "data" / "footage"
OUT = DIR / "veo-enroute"

code = (ROOT / "scripts" / "composite_monitor.py").read_text(encoding="utf-8")
body = code[code.index("def screen(") : code.index("def frames(")]
body = body.replace('(108, "108/70", 83, 26) if later else (90, "120/80", 93, 22)', '(88, "178/102", 127, 18)')
body = body.replace("SIM  BED", "BED")
ns = {"np": np, "cv2": cv2, "W": 620, "H": 380}
exec(body, ns)

sift = cv2.SIFT_create(3000)
gray = lambda f: cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)


def homography(ref_kp, ref_d, frame):
    kp, d = sift.detectAndCompute(gray(frame), None)
    good = [m for m, n in cv2.BFMatcher().knnMatch(ref_d, d, k=2) if m.distance < 0.75 * n.distance]
    if len(good) < 30:
        return None
    h, _ = cv2.findHomography(
        np.float32([ref_kp[m.queryIdx].pt for m in good]), np.float32([kp[m.trainIdx].pt for m in good]), cv2.RANSAC, 3
    )
    return h


def housing(shape, quad):
    mask = np.zeros(shape, np.uint8)
    cv2.rectangle(mask, (375, 160), (1045, 520), 255, -1)
    cv2.fillConvexPoly(mask, np.int32(quad), 0)
    return mask


# Same screen corners as the existing ending, carried to the start frame so the join lines up.
quad6 = np.float32([[519, 236], [908, 241], [888, 489], [531, 491]])
cap = cv2.VideoCapture(str(DIR / "veo-monitor" / "monitor_blank.mp4"))
cap.set(cv2.CAP_PROP_POS_FRAMES, int(6.0 * cap.get(cv2.CAP_PROP_FPS)))
ref = cap.read()[1]
start = cv2.imread(str(OUT / "start.png"))
kp6, d6 = sift.detectAndCompute(gray(ref), housing(ref.shape[:2], quad6))
quad = cv2.perspectiveTransform(quad6[None], homography(kp6, d6, start))[0]
kp0, d0 = sift.detectAndCompute(gray(start), housing(start.shape[:2], quad))
text = np.float32([[[566, 222], [762, 222], [762, 247], [566, 247]]])

src = np.float32([[0, 0], [620, 0], [620, 380], [0, 380]])
for name, offset in (("clip1", 8.0), ("clip2", 16.0)):
    cap = cv2.VideoCapture(str(OUT / f"{name}.mp4"))
    fps = cap.get(cv2.CAP_PROP_FPS)
    writer = cv2.VideoWriter(str(OUT / "_overlay.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), fps, (1280, 720))
    h, i, lost = np.eye(3), 0, 0
    while True:
        ok, f = cap.read()
        if not ok:
            break
        found = homography(kp0, d0, f)
        if found is None:
            lost += 1
        else:
            h = found
        hole = np.zeros(f.shape[:2], np.uint8)
        cv2.fillConvexPoly(hole, np.int32(cv2.perspectiveTransform(text, h)[0]), 255)
        f = cv2.inpaint(f, hole, 4, cv2.INPAINT_TELEA)
        m = cv2.getPerspectiveTransform(src, cv2.perspectiveTransform(quad[None], h)[0])
        warped = cv2.warpPerspective(ns["screen"](96, offset + i / fps, False), m, (1280, 720))
        alpha = cv2.warpPerspective(np.full((380, 620), 255, np.uint8), m, (1280, 720))
        glove = cv2.inRange(cv2.cvtColor(f, cv2.COLOR_BGR2HSV), (4, 150, 140), (24, 255, 255))
        glove = cv2.morphologyEx(glove, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        a = (cv2.GaussianBlur(cv2.subtract(alpha, glove), (3, 3), 0) / 255.0 * 0.96)[..., None]
        writer.write((f * (1 - a) + warped * a).astype(np.uint8))
        i += 1
    writer.release()
    print(name, "frames", i, "tracking lost", lost)

    clip = OUT / f"{name}_monitor.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(OUT / "_overlay.mp4"), "-i", str(OUT / f"{name}.mp4"),
                    "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac",
                    str(clip)], check=True)
    (OUT / "_overlay.mp4").unlink()
# Review file: 42-43 s of the current footage (43-46 was a still hold), then the new clip.
graph = ("[0:v]trim=42:43,setpts=PTS-STARTPTS,fps=30,setsar=1[v0];[1:v]fps=30,setsar=1[v1];[2:v]fps=30,setsar=1[v2];"
         "[0:a]atrim=42:43,asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo[a0];"
         "[1:a]aresample=48000,aformat=channel_layouts=stereo[a1];[2:a]aresample=48000,aformat=channel_layouts=stereo[a2];"
         "[v0][a0][v1][a1][v2][a2]concat=n=3:v=1:a=1[v][a]")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(DIR / "stroke" / "final.mp4"), "-i", str(OUT / "clip1_monitor.mp4"),
                "-i", str(OUT / "clip2_monitor.mp4"), "-filter_complex", graph, "-map", "[v]", "-map", "[a]", "-c:v", "libx264",
                "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart", str(OUT / "join-review.mp4")], check=True)
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(OUT / "join-review.mp4"), "-vf",
                "select='eq(n,30)+eq(n,150)+eq(n,269)+eq(n,270)+eq(n,330)+eq(n,390)+eq(n,450)+eq(n,508)',scale=640:-1,tile=2x4",
                "-frames:v", "1", str(OUT / "sheet.png")], check=True)
