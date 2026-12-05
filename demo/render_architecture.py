"""Render the 12 s architecture reveal from architecture.svg to architecture.mp4."""
import subprocess
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).parent
FPS, SECONDS = 30, 12

JS = r"""
const svg = document.querySelector('svg');
const parts = [...svg.children].filter(e => ['rect','text','path'].includes(e.tagName));
const stepOf = (e) => {
  if (e.tagName === 'rect' && e.getAttribute('width') === '1600') return 0;
  if (e.tagName === 'path') {
    const [x, y] = e.getAttribute('d').slice(1).split(/[HVC ]/).map(Number);
    if (y >= 600) return 5;                       // Gemini Enterprise -> agent -> app
    if (y === 550) return 4;                      // storage
    if (x === 370) return y === 500 ? 3 : 2;      // inputs
    return 3;
  }
  const b = e.getBBox(), x = b.x, y = b.y;
  if (y < 100) return 0;                          // title
  if (y > 800) return 6;                          // closing line
  if (y >= 600) return x < 820 ? 5 : 4;
  if (x < 420) return 1;
  if (x < 820) return 2;
  return 3;
};
const items = parts.map(e => ({ e, s: stepOf(e), len: e.tagName === 'path' ? e.getTotalLength() : 0, dash: e.getAttribute('stroke-dasharray'), mark: e.getAttribute('marker-end') }));
// narration beats (seconds) and the camera for each: [x, y, width]
const at = [0, 0.15, 2, 4, 6, 8, 10.2];
const cam = [[0, 40, 1100], [0, 40, 1100], [0, 60, 1100], [450, 70, 1150], [420, 250, 1100], [0, 270, 1100], [0, 0, 1600]];
const ease = (k) => k < 0 ? 0 : k > 1 ? 1 : k * k * (3 - 2 * k);
window.seek = (t) => {
  let now = 0; at.forEach((a, i) => { if (t >= a) now = i; });
  const k = ease((t - at[now]) / 0.8), from = cam[Math.max(0, now - 1)], to = cam[now];
  const [x, y, w] = to.map((v, i) => from[i] + (v - from[i]) * k);
  svg.setAttribute('viewBox', `${x} ${y} ${w} ${w * 9 / 16}`);
  for (const it of items) {
    if (it.s === 0) continue;
    const p = ease((t - at[it.s]) / 0.55);
    let dim = 1;
    if (now >= 6) dim = 1;
    else if (it.s < now) dim = 1 - 0.65 * ease((t - at[it.s + 1]) / 0.6);
    it.e.style.opacity = p * (now >= 6 && it.s < 6 ? 0.35 + 0.65 * ease((t - at[6]) / 0.6) : dim);
    if (it.e.tagName === 'path') {
      const d = ease((t - at[it.s] - 0.25) / 0.6);
      if (!it.dash) { it.e.style.strokeDasharray = it.len; it.e.style.strokeDashoffset = it.len * (1 - d); }
      it.e.setAttribute('marker-end', d > 0.97 ? it.mark : 'none');
    } else it.e.style.transform = `translateY(${(1 - p) * 18}px)`;
  }
};
"""

svg = (HERE / "architecture.svg").read_text(encoding="utf8")
with sync_playwright() as p:
    try:
        browser = p.chromium.launch()
    except Exception:
        browser = p.chromium.launch(channel="chrome")
    page = browser.new_page(viewport={"width": 1920, "height": 1080})
    page.set_content(f"<style>body{{margin:0;background:#f6f0e5}}svg{{display:block;width:1920px;height:1080px}}</style>{svg}")
    # the background must cover wherever the camera goes
    page.evaluate(JS)
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS), "-i", "-",
                           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", str(HERE / "architecture.mp4")], stdin=subprocess.PIPE)
    for frame in range(FPS * SECONDS):
        page.evaluate(f"seek({frame / FPS})")
        ff.stdin.write(page.screenshot(type="jpeg", quality=93))
    ff.stdin.close()
    ff.wait()
    browser.close()
