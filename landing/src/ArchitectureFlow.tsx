import { useLayoutEffect, useRef, useState } from "react";
import "./ArchitectureFlow.css";

/** Deck layout. Each part is drawn as the thing it is, and a bead runs the arrow. */

type Bend = "straight" | "under" | "dash" | "down";

const LINKS: { id: string; from: string; to: string; bend: Bend; delay: string }[] = [
  { id: "cam", from: "cam", to: "gem-head", bend: "straight", delay: "0s" },
  { id: "voice", from: "voice", to: "flash", bend: "straight", delay: "0.55s" },
  { id: "gps", from: "gps", to: "route", bend: "under", delay: "1.15s" },
  { id: "join", from: "gem", to: "hub", bend: "straight", delay: "1.8s" },
  { id: "case", from: "case", to: "crew", bend: "straight", delay: "2.45s" },
  { id: "gate", from: "gate", to: "disp", bend: "straight", delay: "3.05s" },
  { id: "route", from: "route", to: "hosp", bend: "straight", delay: "3.65s" },
  { id: "ask", from: "ent", to: "ops", bend: "straight", delay: "4.4s" },
  { id: "fs", from: "hub", to: "fs", bend: "down", delay: "5.2s" },
  { id: "cs", from: "hub", to: "cs", bend: "down", delay: "5.55s" },
];

type Pt = { x: number; y: number };
type Box = { left: number; right: number; top: number; mid: number; bottom: number; cx: number };

function boxOf(el: HTMLElement, board: DOMRect): Box {
  const r = el.getBoundingClientRect();
  return {
    left: r.left - board.left,
    right: r.right - board.left,
    top: r.top - board.top,
    mid: r.top - board.top + r.height / 2,
    bottom: r.bottom - board.top,
    cx: r.left - board.left + r.width / 2,
  };
}

function shorten(a: Pt, b: Pt, pad: number): Pt {
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const len = Math.hypot(dx, dy) || 1;
  return { x: b.x - (dx / len) * pad, y: b.y - (dy / len) * pad };
}

export default function ArchitectureFlow() {
  const boardRef = useRef<HTMLDivElement>(null);
  const [paths, setPaths] = useState<Record<string, string>>({});

  useLayoutEffect(() => {
    const board = boardRef.current;
    if (!board) return;

    const draw = () => {
      const root = board.getBoundingClientRect();
      if (root.width < 40) return;
      const boxes = new Map<string, Box>();
      board.querySelectorAll<HTMLElement>("[data-id]").forEach((el) => {
        boxes.set(el.dataset.id || "", boxOf(el, root));
      });
      const bottom = board.querySelector(".stitch-bottom");
      const floor = bottom
        ? bottom.getBoundingClientRect().top - root.top - 6
        : root.height;

      const next: Record<string, string> = {};
      for (const link of LINKS) {
        const a = boxes.get(link.from);
        const b = boxes.get(link.to);
        if (!a || !b) continue;

        if (link.bend === "down") {
          const x = Math.min(Math.max(b.cx, a.left + 18), a.right - 18);
          const start = { x, y: a.bottom };
          const end = shorten(start, { x: b.cx, y: b.top }, 9);
          next[link.id] = `M ${start.x} ${start.y} L ${end.x} ${end.y}`;
          continue;
        }

        if (link.bend === "under") {
          const start = { x: a.right + 2, y: a.mid };
          const end = shorten(start, { x: b.left, y: b.mid }, 9);
          const dip = Math.min(floor, Math.max(start.y, end.y) + 46);
          next[link.id] =
            `M ${start.x} ${start.y} C ${start.x + 28} ${dip}, ${end.x - 36} ${dip}, ${end.x} ${end.y}`;
          continue;
        }

        if (link.bend === "dash") {
          const start = { x: a.right + 2, y: a.mid };
          const aim = { x: b.left, y: b.top + (b.bottom - b.top) * 0.72 };
          const end = shorten(start, aim, 8);
          const lift = (start.y + end.y) / 2;
          next[link.id] =
            `M ${start.x} ${start.y} C ${start.x + 36} ${start.y}, ${end.x - 8} ${lift}, ${end.x} ${end.y}`;
          continue;
        }

        const start = { x: a.right + 2, y: a.mid };
        const end = shorten(start, { x: b.left - 1, y: b.mid }, 8);
        next[link.id] = `M ${start.x} ${start.y} L ${end.x} ${end.y}`;
      }
      setPaths(next);
    };

    draw();
    const ro = new ResizeObserver(draw);
    ro.observe(board);
    document.fonts?.ready.then(draw);
    return () => ro.disconnect();
  }, []);

  return (
    <div className="stitch" ref={boardRef} aria-label="How the system is stitched together">
      <svg className="stitch-wires" aria-hidden>
        <defs>
          <marker id="stitch-head" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
            <path d="M0 0.6 L7 4 L0 7.4 Z" />
          </marker>
        </defs>
        {LINKS.map((link) => {
          const d = paths[link.id];
          if (!d) return null;
          return (
            <g key={link.id}>
              <path
                d={d}
                className={link.bend === "dash" ? "stitch-line is-dash" : "stitch-line"}
                markerEnd="url(#stitch-head)"
              />
              <circle
                r="4.2"
                className="stitch-bead"
                style={{
                  ["--path" as string]: `path('${d}')`,
                  animationDelay: link.delay,
                }}
              />
            </g>
          );
        })}
      </svg>

      <div className="stitch-top">
        <p className="stitch-lab lab-scene">At the scene</p>
        <div className="piece piece-cam" data-id="cam">
          <span className="finder" aria-hidden>
            <i className="finder-glass" />
            <i className="finder-rec" />
          </span>
          <span>
            <strong>Body camera</strong>
            <em>Video frames and monitor</em>
          </span>
        </div>
        <div className="piece piece-voice" data-id="voice">
          <span className="wave" aria-hidden>
            <i />
            <i />
            <i />
            <i />
            <i />
          </span>
          <span>
            <strong>Medic voice</strong>
            <em>Hands-free commands</em>
          </span>
        </div>
        <div className="piece piece-gps" data-id="gps">
          <span className="handset" aria-hidden>
            <svg viewBox="0 0 28 46">
              <rect x="3" y="2" width="22" height="42" rx="5" />
              <circle cx="14" cy="20" r="3.2" className="pin-head" />
              <path d="M14 23.2 L14 31" className="pin-stem" />
            </svg>
          </span>
          <span>
            <strong>Phone GPS</strong>
            <em>Live position of the unit</em>
          </span>
        </div>

        <p className="stitch-lab lab-gem">Understand</p>
        <div className="gem-rack" data-id="gem">
          <header data-id="gem-head">
            <img className="brand brand-lg" src="/brands/gemini.png" alt="" />
            <span>
              <strong>Gemini</strong>
              <em>Agent Platform</em>
            </span>
          </header>
          <div className="mod mod-flash" data-id="flash">
            <span>
              <strong>3.5 Flash</strong>
              <em>Scene, monitor, reroute reason</em>
            </span>
          </div>
          <div className="mod mod-live" data-id="live">
            <span>
              <strong>Live API</strong>
              <em>Spoken commands</em>
            </span>
          </div>
        </div>

        <p className="stitch-lab lab-os">Decide and record</p>
        <div className="os-bezel" data-id="hub">
          <header>
            <img className="brand brand-lg" src="/mark.png" alt="" />
            <span>
              <strong>FirstHandOS</strong>
              <em>
                <img className="brand brand-sm" src="/brands/google-cloud.png" alt="" />
                Cloud Run
              </em>
            </span>
          </header>
          <div className="mod mod-record" data-id="case">
            <span className="sheet" aria-hidden>
              <i />
              <i />
              <i />
            </span>
            <span>
              <strong>Case record</strong>
              <em>Facts with their source</em>
            </span>
          </div>
          <div className="mod mod-gate" data-id="gate">
            <span className="yes" style={{ animationDelay: "3.7s" }} aria-hidden>
              <svg viewBox="0 0 16 16">
                <path d="M3.2 8.2 L6.4 11.4 L12.8 4.6" />
              </svg>
            </span>
            <span>
              <strong>Approval gate</strong>
              <em>A person says yes</em>
            </span>
          </div>
          <div className="mod mod-route" data-id="route">
            <span className="route-mark" aria-hidden>
              <svg viewBox="0 0 28 16">
                <path d="M3 12 C 10 12, 12 4, 25 4" />
                <circle cx="3" cy="12" r="2" />
                <circle cx="25" cy="4" r="2" />
              </svg>
            </span>
            <span>
              <strong>Routing</strong>
              <em>Diversion and travel time</em>
            </span>
          </div>
        </div>

        <p className="stitch-lab lab-who">People</p>
        <div className="who who-crew" data-id="crew">
          <span className="yes" style={{ animationDelay: "3.55s" }} aria-hidden>
            <svg viewBox="0 0 16 16">
              <path d="M3.2 8.2 L6.4 11.4 L12.8 4.6" />
            </svg>
          </span>
          <span>
            <strong>Crew</strong>
            <em>Approves the pre-alert</em>
          </span>
        </div>
        <div className="who who-disp" data-id="disp">
          <span className="yes" style={{ animationDelay: "4.15s" }} aria-hidden>
            <svg viewBox="0 0 16 16">
              <path d="M3.2 8.2 L6.4 11.4 L12.8 4.6" />
            </svg>
          </span>
          <span>
            <strong>Dispatch</strong>
            <em>Approves the reroute</em>
          </span>
        </div>
        <div className="who who-hosp" data-id="hosp">
          <span className="yes" style={{ animationDelay: "4.75s" }} aria-hidden>
            <svg viewBox="0 0 16 16">
              <path d="M3.2 8.2 L6.4 11.4 L12.8 4.6" />
            </svg>
          </span>
          <span>
            <strong>Receiving hospital</strong>
            <em>Accepts the patient</em>
          </span>
        </div>
      </div>

      <div className="stitch-bottom">
        <div className="ask" data-id="ent">
          <img className="brand" src="/brands/gemini.png" alt="" />
          <span>
            <strong>Gemini Enterprise</strong>
            <em>Staff ask in plain words</em>
          </span>
        </div>
        <div className="agent" data-id="ops">
          <img className="brand" src="/brands/google-cloud.png" alt="" />
          <span>
            <strong>Operations agent</strong>
            <em>Reads the live case. Does not send.</em>
          </span>
        </div>
        <div className="stores">
          <div className="store store-db" data-id="fs">
            <img src="/brands/firebase.svg" alt="" />
            <strong>Firestore</strong>
            <em>Case state</em>
          </div>
          <div className="store store-box" data-id="cs">
            <img src="/brands/cloud-storage.svg" alt="" />
            <strong>Cloud Storage</strong>
            <em>Sent reports</em>
          </div>
        </div>
      </div>
    </div>
  );
}
