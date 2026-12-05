"""Draw the simulated monitor onto the blank screen in the Veo end clip, then append it to the stroke footage."""
import subprocess
from pathlib import Path
import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / "data" / "footage"
src_code = (ROOT / "scripts" / "composite_monitor.py").read_text(encoding="utf-8")
body = src_code[src_code.index("def screen("):src_code.index("def frames(")]
body = body.replace('(108, "108/70", 83, 26) if later else (90, "120/80", 93, 22)', '(88, "178/102", 127, 18)')
body = body.replace("SIM  BED", "BED")
ns = {"np": np, "cv2": cv2, "W": 620, "H": 380}
exec(body, ns)

QUAD = np.float32([[519, 236], [908, 241], [888, 489], [531, 491]])  # screen at REF seconds
REF, ON = 6.0, 5.2  # reference frame, power-on time
cap = cv2.VideoCapture(str(DIR / "veo-monitor" / "monitor_blank.mp4"))
fps = cap.get(cv2.CAP_PROP_FPS)
clip = []
while True:
    ok, f = cap.read()
    if not ok:
        break
    clip.append(f)

sift = cv2.SIFT_create(3000)
ref = cv2.cvtColor(clip[int(REF * fps)], cv2.COLOR_BGR2GRAY)
mask = np.zeros(ref.shape, np.uint8)
cv2.rectangle(mask, (375, 160), (1045, 520), 255, -1)  # monitor housing
cv2.fillConvexPoly(mask, np.int32(QUAD), 0)
kp0, d0 = sift.detectAndCompute(ref, mask)

TEXT = np.float32([[527, 201], [728, 202], [728, 222], [527, 221]])  # garbled generated lettering at REF


def clean(f):
    kp, d = sift.detectAndCompute(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), None)
    good = [m for m, n in cv2.BFMatcher().knnMatch(d0, d, k=2) if m.distance < 0.75 * n.distance]
    if len(good) < 40:
        return f
    h, _ = cv2.findHomography(np.float32([kp0[m.queryIdx].pt for m in good]),
                              np.float32([kp[m.trainIdx].pt for m in good]), cv2.RANSAC, 3)
    hole = np.zeros(f.shape[:2], np.uint8)
    cv2.fillConvexPoly(hole, np.int32(cv2.perspectiveTransform(TEXT[None], h)[0]), 255)
    return cv2.inpaint(f, hole, 4, cv2.INPAINT_TELEA)


src = np.float32([[0, 0], [620, 0], [620, 380], [0, 380]])
out = DIR / "veo-monitor" / "_overlay.mp4"
writer = cv2.VideoWriter(str(out), cv2.VideoWriter_fourcc(*"mp4v"), fps, (1280, 720))
for i, f in enumerate(clip):
    t = i / fps
    if t >= 3.8:
        f = clean(f)
        clip[i] = f
    if t >= ON:
        kp, d = sift.detectAndCompute(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), None)
        good = [m for m, n in cv2.BFMatcher().knnMatch(d0, d, k=2) if m.distance < 0.75 * n.distance]
        h, _ = cv2.findHomography(np.float32([kp0[m.queryIdx].pt for m in good]),
                                  np.float32([kp[m.trainIdx].pt for m in good]), cv2.RANSAC, 3)
        q = cv2.perspectiveTransform(QUAD[None], h)[0]
        m = cv2.getPerspectiveTransform(src, q)
        warped = cv2.warpPerspective(ns["screen"](96, t, False), m, (1280, 720))
        alpha = cv2.warpPerspective(np.full((380, 620), 255, np.uint8), m, (1280, 720))
        hsv = cv2.cvtColor(f, cv2.COLOR_BGR2HSV)
        glove = cv2.inRange(hsv, (4, 150, 140), (24, 255, 255))  # keep the gloved hand in front
        glove = cv2.morphologyEx(glove, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        alpha = cv2.GaussianBlur(cv2.subtract(alpha, glove), (3, 3), 0) / 255.0
        alpha = (alpha * min(1.0, (t - ON) / 0.35) * 0.96)[..., None]
        f = (f * (1 - alpha) + warped * alpha).astype(np.uint8)
    writer.write(f)
# hold the final lit screen with live waveforms so it can be read
last_q = q
for j in range(int(3 * fps)):
    t = len(clip) / fps + j / fps
    m = cv2.getPerspectiveTransform(src, last_q)
    warped = cv2.warpPerspective(ns["screen"](96, t, False), m, (1280, 720))
    a = cv2.warpPerspective(np.full((380, 620), 255, np.uint8), m, (1280, 720))
    glove = cv2.inRange(cv2.cvtColor(clip[-1], cv2.COLOR_BGR2HSV), (4, 150, 140), (24, 255, 255))
    a = (cv2.subtract(a, glove) / 255.0 * 0.96)[..., None]
    writer.write((clip[-1] * (1 - a) + warped * a).astype(np.uint8))
writer.release()

end = DIR / "veo-monitor" / "monitor_end.mp4"
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(out), "-i", str(DIR / "veo-monitor" / "monitor_blank.mp4"),
                "-map", "0:v", "-map", "1:a", "-af", "apad", "-shortest", "-c:v", "libx264", "-crf", "20",
                "-pix_fmt", "yuv420p", "-c:a", "aac", str(end)], check=True)
graph = ("[0:v]fps=30,setsar=1[v0];[1:v]fps=30,scale=1280:720,setsar=1[v1];"
         "[0:a]aresample=48000,aformat=channel_layouts=stereo[a0];[1:a]aresample=48000,aformat=channel_layouts=stereo[a1];"
         "[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(DIR / "stroke" / "main.mp4"), "-i", str(end),
                "-filter_complex", graph, "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "20",
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart",
                str(DIR / "stroke" / "main_full.mp4")], check=True)
out.unlink()
