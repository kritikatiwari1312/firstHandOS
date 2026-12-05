"""Heavy, repeatable degradation: data/footage/final/{name}.mp4 -> {name}-noisy.mp4 (40 s, 24 fps)."""
import numpy as np
import cv2

from composite_monitor import H, OUT, QUAD, ROOT, SRC, TMP, W, ffmpeg, frames, track

FPS = 24
SIREN = ROOT / "data" / "sources" / "Whelen.ogg"
BUMPS = [2.2, 5.6, 11.0, 17.5, 25.2, 27.9, 30.9, 34.5, 37.8]  # potholes / jolts
GLITCH = [(24.6, 25.5), (26.8, 27.7), (28.6, 29.2), (33.0, 33.6), (36.2, 37.0)]
DROPOUT = [(25.9, 26.15), (31.4, 31.6)]  # monitor signal lost
FREEZE = [(12.4, 12.9), (35.2, 35.6)]  # camera link stalls


def within(t, spans):
    return any(a <= t < b for a, b in spans)


def glitch_monitor(f, quad, t, rng):
    src = np.float32([[0, 0], [W, 0], [W, H], [0, H]])
    m = cv2.getPerspectiveTransform(np.float32(quad), src)
    s = cv2.warpPerspective(f, m, (W, H))
    if within(t, DROPOUT):
        s[:] = (18, 10, 6)
        cv2.putText(s, "NO SIGNAL", (150, 205), cv2.FONT_HERSHEY_SIMPLEX, 2, (90, 90, 230), 4)
    elif within(t, GLITCH):
        for _ in range(9):  # horizontal tearing
            y, h = rng.integers(0, H - 40), rng.integers(6, 40)
            s[y:y + h] = np.roll(s[y:y + h], int(rng.integers(-90, 90)), axis=1)
        s[..., 2] = np.roll(s[..., 2], 14, axis=1)  # colour split
        s[..., 0] = np.roll(s[..., 0], -10, axis=1)
        s = (s * rng.uniform(0.35, 1.15)).clip(0, 255).astype(np.uint8)
    band = int((t * 230) % (H + 120)) - 60  # refresh banding, always on
    s[max(band, 0):max(band + 55, 0)] = (s[max(band, 0):max(band + 55, 0)] * 0.6).astype(np.uint8)
    inv = np.linalg.inv(m)
    back = cv2.warpPerspective(s, inv, (1280, 720))
    mask = cv2.warpPerspective(np.full((H, W), 255, np.uint8), inv, (1280, 720)) > 127
    f[mask] = back[mask]
    return f


def camera(f, t, rng):
    jolt = sum(np.exp(-(t - b) * 5) for b in BUMPS if 0 <= t - b < 1)
    engine = 1.0 if t >= 24 else 0.45
    dx = engine * (9 * np.sin(t * 11) + rng.normal(0, 3)) + jolt * 55 * np.sin((t * 37))
    dy = engine * (7 * np.sin(t * 17) + rng.normal(0, 3)) + jolt * 70 * np.cos((t * 31))
    angle = 1.2 * np.sin(t * 2.3) + jolt * 7 * np.sin(t * 23)
    m = cv2.getRotationMatrix2D((640, 360), angle, 1.12)
    m[:, 2] += (dx, dy)
    f = cv2.warpAffine(f, m, (1280, 720), borderMode=cv2.BORDER_REFLECT)
    if jolt > 0.25:  # directional motion blur
        k = int(9 + 22 * min(jolt, 1)) | 1
        kernel = np.eye(k, dtype=np.float32) / k
        f = cv2.filter2D(f, -1, kernel)
    flare = max(np.exp(-((t - c) / 0.35) ** 2) for c in (7.0, 20.5, 28.1, 38.6))  # sun through windows
    f = np.clip(f * (1 + 0.9 * flare) + 60 * flare, 0, 255)
    if within(t, [(32.2, 33.0)]):  # under trees / tunnel
        f = f * 0.35
    f = f + rng.normal(0, 7 if t < 32 else 12, f.shape[:2])[..., None]
    f = np.clip(f, 0, 255).astype(np.uint8)
    smear = f[40:300, 40:330]
    f[40:300, 40:330] = cv2.GaussianBlur(smear, (0, 0), 6)  # smudge on the lens
    return f


def main():
    TMP.mkdir(parents=True, exist_ok=True)
    quads = track(frames(SRC / "crash-4-ambulance.mp4")[0])
    quads = quads + quads[::-1]
    for name in ("main", "alternate", "unreadable"):
        rng = np.random.default_rng(7)
        clip, _ = frames(OUT / f"{name}.mp4")
        raw = TMP / f"{name}.mp4"
        writer = cv2.VideoWriter(str(raw), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (1280, 720))
        held = None
        for i, f in enumerate(clip):
            t = i / FPS
            j = i - 24 * FPS
            if 0 <= j < len(quads):
                f = glitch_monitor(f, quads[j], t, rng)
            f = camera(f, t, rng)
            if within(t, FREEZE) and held is not None:
                f = held
            else:
                held = f
            writer.write(f)
        writer.release()
        cut = "*".join(f"(1-between(t,{a},{b}))" for a, b in [(4.4, 4.7), (13.1, 13.4), (26.0, 26.3)])
        graph = (f"[1:a]aresample=48000,volume='if(between(t,3,9)+between(t,24,34),0.6,0.15)':eval=frame[s];"
                 f"[2:a]volume=0.7[r];[3:a]volume='0.5*(between(t,6.1,6.5)+between(t,18,18.7))':eval=frame[h];"
                 f"[0:a][s][r][h]amix=inputs=4:duration=first:normalize=0,volume='{cut}':eval=frame,alimiter=limit=0.95[a]")
        ffmpeg("-i", OUT / f"{name}.mp4", "-stream_loop", "-1", "-i", SIREN,
               "-f", "lavfi", "-i", "anoisesrc=color=brown:amplitude=0.3:r=48000",
               "-f", "lavfi", "-i", "sine=frequency=415:r=48000", "-i", raw,
               "-filter_complex", graph, "-map", "4:v", "-map", "[a]", "-t", "40", "-c:v", "libx264", "-crf", "25",
               "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart", OUT / f"{name}-noisy.mp4")
        raw.unlink()
    TMP.rmdir()


if __name__ == "__main__":
    main()
