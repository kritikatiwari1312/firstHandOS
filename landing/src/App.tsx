import {
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
  type FormEvent,
} from "react";
import { useReducedMotion } from "framer-motion";
import ArchitectureFlow from "./ArchitectureFlow";
import LiveEventConsole from "./LiveEventConsole";
import "./App.css";

const LIVE = "https://firsthandos-326060179175.us-central1.run.app";

const MARQUEE = [
  "Draft v3 before the doors open",
  "Human Confirm is the only send",
  "Unknown stays Unknown",
  "Ack ≠ bay ready",
  "Camera + voice → numbered handover",
  "Virginia Beach General · stroke case",
];

const FAQ = [
  {
    q: "What if the medic says something wrong?",
    a: "They fix it before Confirm. Every filed fact traces to a moment. Nothing finalizes without a human yes.",
  },
  {
    q: "Where does the audio and camera go?",
    a: "Into the case record for that run. This site never uploads patient footage. The live demo is a private recorded stroke case.",
  },
  {
    q: "Is Confirm the same as bay ready?",
    a: "No. Confirm sends the draft. Acknowledge accepts that version. Bay ready is a separate nurse signal.",
  },
  {
    q: "What stays Unknown?",
    a: "Anything not captured. FirstHandOS does not invent vitals or last-seen times to look complete.",
  },
  {
    q: "Can Gemini reroute the truck?",
    a: "No. Gemini can name the next stroke center. Dispatch approves, then the medic says Confirm. Neither yes is skipped.",
  },
] as const;

/** Auto-plays the live-event console once the section enters view */
const SCENE_DURATION_MS = 14000;

function useSceneAutoPlay(reduce: boolean | null) {
  const ref = useRef<HTMLElement>(null);
  const [progress, setProgress] = useState(0);
  const [playing, setPlaying] = useState(false);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (reduce) {
      setProgress(1);
      setPlaying(false);
      return;
    }

    let raf = 0;
    let start = 0;
    let begun = false;

    const tick = (now: number) => {
      if (!start) start = now;
      const p = Math.min(1, (now - start) / SCENE_DURATION_MS);
      setProgress(p);
      if (p < 1) {
        raf = requestAnimationFrame(tick);
      } else {
        setPlaying(false);
      }
    };

    const io = new IntersectionObserver(
      ([entry]) => {
        if (!entry?.isIntersecting || begun) return;
        begun = true;
        setPlaying(true);
        setProgress(0);
        start = 0;
        raf = requestAnimationFrame(tick);
      },
      { threshold: 0.28, rootMargin: "0px 0px -12% 0px" },
    );
    io.observe(el);

    return () => {
      io.disconnect();
      cancelAnimationFrame(raf);
    };
  }, [reduce]);

  return { ref, progress, playing };
}

export default function App() {
  const reduce = useReducedMotion();
  const [menu, setMenu] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const [dialog, setDialog] = useState(false);
  const [sent, setSent] = useState(false);
  const [faqOpen, setFaqOpen] = useState<number | null>(0);
  const titleId = useId();
  const { ref: sceneRef, progress: sceneProgress, playing: scenePlaying } =
    useSceneAutoPlay(reduce);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 40);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  const openPilot = useCallback(() => {
    setSent(false);
    setDialog(true);
    setMenu(false);
  }, []);

  const onPilot = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setSent(true);
  };

  return (
    <div className="site">
      <header className={scrolled ? "top is-solid" : "top"}>
        <a className="brand" href="#top" aria-label="FirstHandOS home">
          <img className="brand-mark" src="/mark.png" alt="" width={32} height={32} />
          <img className="brand-logo" src="/logo.png" alt="FirstHandOS" />
        </a>
        <nav className="desk-nav" aria-label="Primary">
          <a href="#scene">The call</a>
          <a href="#product">Architecture</a>
          <a href="#command">Command</a>
          <a href="#faq">FAQ</a>
        </nav>
        <div className="top-actions">
          <a className="btn ghost" href={LIVE} target="_blank" rel="noreferrer">
            See the stroke case
          </a>
          <button type="button" className="btn solid" onClick={openPilot}>
            Request a pilot
          </button>
          <button
            type="button"
            className="burger"
            aria-expanded={menu}
            aria-controls="mobile-nav"
            onClick={() => setMenu((m) => !m)}
          >
            <span />
            <span />
            <span />
          </button>
        </div>
      </header>

      {menu && (
        <div id="mobile-nav" className="mobile-nav">
          <a href="#scene" onClick={() => setMenu(false)}>
            The call
          </a>
          <a href="#product" onClick={() => setMenu(false)}>
            Architecture
          </a>
          <a href="#command" onClick={() => setMenu(false)}>
            Command
          </a>
          <a href="#faq" onClick={() => setMenu(false)}>
            FAQ
          </a>
          <button type="button" className="btn solid" onClick={openPilot}>
            Request a pilot
          </button>
        </div>
      )}

      <main id="top">
        {/* 1. Hero — matched to Abridge geometry: stage + trust band */}
        <section className="hero">
          <div className="hero-stage">
            <div className="hero-media">
              <video
                className="hero-video"
                src="/ambulance-boxes.mp4"
                autoPlay
                muted
                loop
                playsInline
                poster="/landing-poster.jpg"
              />
              <div className="hero-scrim" aria-hidden />
            </div>
            <div className="hero-container">
              <div className="hero-copy">
                <p className="eyebrow light">EMS handover · camera + voice</p>
                <h1>Both hands on the patient. The ER already knows.</h1>
                <p className="hero-sub">
                  FirstHandOS turns body-camera context and crew speech into a numbered hospital
                  draft while care continues. Confirm is the only send. Acknowledge and bay ready
                  stay separate jobs.
                </p>
                <div className="hero-cta">
                  <a className="btn solid" href={LIVE} target="_blank" rel="noreferrer">
                    Open the live demo
                  </a>
                  <button type="button" className="btn ghost-light" onClick={openPilot}>
                    Request a pilot
                  </button>
                </div>
              </div>
              <a className="hero-spot" href={LIVE} target="_blank" rel="noreferrer">
                <p className="spot-kicker">Live product</p>
                <p className="spot-title">Private stroke case · no account needed</p>
                <span className="spot-go">Try it →</span>
              </a>
            </div>
          </div>
          <div className="trust-band">
            <div className="marquee" aria-hidden>
              <div className="marquee-track">
                {[...MARQUEE, ...MARQUEE].map((item, i) => (
                  <span key={`${item}-${i}`}>{item}</span>
                ))}
              </div>
            </div>
          </div>
        </section>

        {/* Live Event Timeline console — auto-plays when section enters view */}
        <section id="scene" className="scene" ref={sceneRef}>
          <div className="wrap ss-wrap">
            <LiveEventConsole
              progress={sceneProgress}
              playing={scenePlaying}
              recordHref={LIVE}
            />
            <p className="scene-note">
              {scenePlaying
                ? "Speech becomes the draft while care continues"
                : sceneProgress >= 1
                  ? "Replay complete — Confirm sent · hospital acknowledged"
                  : "Scroll here — the call replays itself"}
            </p>
          </div>
        </section>

        <section id="product" className="arch">
          <div className="wrap">
            <p className="eyebrow">Architecture</p>
            <h2>
              From the scene to a prepared hospital
              <span className="end-dot">.</span>
            </h2>
            <ArchitectureFlow />
            <p className="arch-rule">
              Nothing is sent, and nobody is rerouted, until a person approves.
            </p>
          </div>
        </section>

        <section id="command" className="command">
          <div className="wrap command-grid">
            <div>
              <p className="eyebrow">When plans change</p>
              <h2>
                Hospital full. New plan. People still decide
                <span className="end-dot">.</span>
              </h2>
              <p className="lede">
                Gemini can name the next stroke center. Nobody moves until dispatch and the medic
                each say yes.
              </p>
              <ul className="command-points">
                <li>
                  <strong>Virginia Beach General goes on diversion.</strong> The stroke center cannot
                  take her.
                </li>
                <li>
                  <strong>Gemini suggests Princess Anne.</strong> Stroke-ready, CT free, a neurologist
                  on call. Sixteen minutes out.
                </li>
                <li>
                  <strong>Dispatch approves.</strong> Then the medic says Confirm. Neither yes is
                  skipped.
                </li>
                <li>
                  <strong>Princess Anne is pre-alerted.</strong> The first hospital’s draft is not
                  silently rewritten.
                </li>
              </ul>
            </div>

            <aside className="cmd" aria-label="Command picture for unit MED-7">
              <p className="cmd-stamp">Dispatch approved</p>
              <header className="cmd-top">
                <span>MED-7 · stroke</span>
                <time>18:04</time>
              </header>
              <div className="cmd-stats">
                <p>
                  <em>On diversion</em>
                  <strong>VB General</strong>
                </p>
                <p>
                  <em>Suggested</em>
                  <strong>Princess Anne</strong>
                </p>
                <p>
                  <em>Travel</em>
                  <strong>16 min</strong>
                </p>
              </div>
              <div className="cmd-lane">
                <p className="is-shut">
                  <strong>VB General</strong>
                  <em>On diversion</em>
                </p>
                <span className="cmd-lane-line" aria-hidden />
                <p className="is-open">
                  <strong>Princess Anne</strong>
                  <em>CT free · neuro on call</em>
                </p>
              </div>
              <ol className="cmd-log">
                <li>Diversion noted</li>
                <li>Gemini suggested Princess Anne</li>
                <li>Dispatch approved</li>
                <li className="is-wait">Medic to confirm</li>
              </ol>
            </aside>
          </div>
        </section>

        <section className="close" id="close">
          <div className="wrap close-grid">
            <div>
              <h2>
                See the stroke case
                <span className="end-dot">.</span>
              </h2>
              <p className="close-note">
                The same private run this page walked through. No account. Desktop Chrome or Edge.
                Do not upload real patient footage.
              </p>
            </div>
            <div className="close-actions">
              <a className="close-row is-live" href={LIVE} target="_blank" rel="noreferrer">
                <span>
                  <strong>Open the stroke case</strong>
                  <em>Opens the live product in a new tab.</em>
                </span>
              </a>
              <button type="button" className="close-row" onClick={openPilot}>
                <span>
                  <strong>Request a pilot</strong>
                  <em>Your service. Name, work email, and we follow up.</em>
                </span>
              </button>
            </div>
          </div>
        </section>

        <section id="faq" className="faq">
          <div className="wrap faq-grid">
            <div>
              <p className="eyebrow">FAQ</p>
              <h2>
                What a crew asks first
                <span className="end-dot">.</span>
              </h2>
            </div>
            <div className="faq-list">
              {FAQ.map((item, i) => {
                const open = faqOpen === i;
                return (
                  <div key={item.q} className={open ? "faq-item open" : "faq-item"}>
                    <button type="button" aria-expanded={open} onClick={() => setFaqOpen(open ? null : i)}>
                      {item.q}
                      <span aria-hidden>{open ? "–" : "+"}</span>
                    </button>
                    {open && <p>{item.a}</p>}
                  </div>
                );
              })}
            </div>
          </div>
        </section>
      </main>

      <footer className="foot">
        <div className="wrap foot-grid">
          <div>
            <img className="foot-logo" src="/logo.png" alt="FirstHandOS" />
            <p>Both hands on the patient. The ER already knows.</p>
          </div>
          <div className="foot-cols">
            <div>
              <p className="foot-label">Product</p>
              <a href={`${LIVE}/console`} target="_blank" rel="noreferrer">
                Crew
              </a>
              <a href={`${LIVE}/hospital`} target="_blank" rel="noreferrer">
                Hospital
              </a>
              <a href={`${LIVE}/dispatch`} target="_blank" rel="noreferrer">
                Command
              </a>
            </div>
            <div>
              <p className="foot-label">Company</p>
              <a href="#product">Architecture</a>
              <a href="#faq">FAQ</a>
              <button type="button" onClick={openPilot}>
                Pilot
              </button>
            </div>
          </div>
        </div>
      </footer>

      {dialog && (
        <div className="dialog-back" role="presentation" onClick={() => setDialog(false)}>
          <div
            className="dialog"
            role="dialog"
            aria-modal="true"
            aria-labelledby={titleId}
            onClick={(e) => e.stopPropagation()}
          >
            <button type="button" className="dialog-x" aria-label="Close" onClick={() => setDialog(false)}>
              ×
            </button>
            <h2 id={titleId}>Request a pilot</h2>
            {sent ? (
              <p className="lede">Thanks — we will follow up with next steps for your service.</p>
            ) : (
              <form onSubmit={onPilot}>
                <label>
                  Name
                  <input name="name" required autoComplete="name" />
                </label>
                <label>
                  Work email
                  <input name="email" type="email" required autoComplete="email" />
                </label>
                <label>
                  Service / hospital
                  <input name="org" required />
                </label>
                <button type="submit" className="btn solid wide">
                  Send request
                </button>
              </form>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
