import { motion, useReducedMotion, useScroll, useSpring } from "framer-motion";
import { useCallback, useEffect, useState } from "react";
import AskEarlier from "./AskEarlier";
import ArchitectureFlow from "./ArchitectureFlow";
import OwnFootage from "./OwnFootage";
import LiveAlerts from "./LiveAlerts";
import LiveEventConsole from "./LiveEventConsole";
import PilotDialog from "./PilotDialog";
import Problem from "./Problem";
import Reveal from "./Reveal";
import Safety from "./Safety";
import Stats from "./Stats";
import Views from "./Views";
import { FAQ, LIVE, MARQUEE, REPO } from "./content";
import { useSceneAutoPlay } from "./useSceneAutoPlay";
import "./App.css";
import "./motion.css";
import "./sections.css";

const NAV = [
  ["#scene", "The call"],
  ["#evidence", "Evidence"],
  ["#views", "Product"],
  ["#safety", "Safety"],
  ["#command", "Command"],
  ["#faq", "FAQ"],
] as const;

const HEADLINE = "Both hands on the patient. The ER already knows.".split(" ");

export default function App() {
  const reduce = useReducedMotion();
  const [menu, setMenu] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const [dialog, setDialog] = useState(false);
  const [faqOpen, setFaqOpen] = useState<number | null>(0);
  const { ref: sceneRef, progress, playing } = useSceneAutoPlay(reduce);
  const { scrollYProgress } = useScroll();
  const bar = useSpring(scrollYProgress, { stiffness: 120, damping: 30 });

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 40);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  const openPilot = useCallback(() => {
    setDialog(true);
    setMenu(false);
  }, []);
  const closePilot = useCallback(() => setDialog(false), []);

  return (
    <div className="site">
      <motion.div className="progress" style={{ scaleX: bar }} aria-hidden />
      <header className={scrolled ? "top is-solid" : "top"}>
        <a className="brand" href="#top" aria-label="FirstHandOS home">
          <img className="brand-mark" src="/mark.png" alt="" width={32} height={32} />
          <img className="brand-logo" src="/logo.png" alt="FirstHandOS" />
        </a>
        <nav className="desk-nav" aria-label="Primary">
          {NAV.map(([href, label]) => (
            <a key={href} href={href}>
              {label}
            </a>
          ))}
        </nav>
        <div className="top-actions">
          <a className="btn ghost" href={LIVE} target="_blank" rel="noreferrer">
            See the stroke case
          </a>
          <button type="button" className="btn solid" onClick={openPilot}>
            Talk about a pilot
          </button>
          <button
            type="button"
            className="burger"
            aria-label="Menu"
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
          {NAV.map(([href, label]) => (
            <a key={href} href={href} onClick={() => setMenu(false)}>
              {label}
            </a>
          ))}
          <button type="button" className="btn solid" onClick={openPilot}>
            Talk about a pilot
          </button>
        </div>
      )}

      <main id="top">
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
                <h1 aria-label={HEADLINE.join(" ")}>
                  {HEADLINE.map((word, i) => (
                    <motion.span
                      key={i}
                      className="word"
                      aria-hidden
                      initial={reduce ? false : { opacity: 0, y: 36, rotate: 3 }}
                      animate={{ opacity: 1, y: 0, rotate: 0 }}
                      transition={{ delay: 0.15 + i * 0.07, duration: 0.7, ease: [0.22, 1, 0.36, 1] }}
                    >
                      {word}
                    </motion.span>
                  ))}
                </h1>
                <motion.p
                  className="hero-sub"
                  initial={reduce ? false : { opacity: 0, y: 16 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: 0.95, duration: 0.6 }}
                >
                  FirstHandOS turns body-camera context and crew speech into a numbered hospital
                  draft while care continues. Confirm is the only send. Acknowledge and bay ready
                  stay separate jobs.
                </motion.p>
                <motion.div
                  className="hero-cta"
                  initial={reduce ? false : { opacity: 0, y: 16 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: 1.1, duration: 0.6 }}
                >
                  <a className="btn solid" href={LIVE} target="_blank" rel="noreferrer">
                    Open the live demo
                  </a>
                  <a className="btn ghost-light" href={REPO} target="_blank" rel="noreferrer">
                    Read the code
                  </a>
                </motion.div>
              </div>
              <motion.a
                className="hero-spot"
                href={LIVE}
                target="_blank"
                rel="noreferrer"
                initial={reduce ? false : { opacity: 0, x: 40 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ delay: 1.3, duration: 0.7 }}
              >
                <LiveAlerts />
                <span className="spot-go">Try it, no account needed →</span>
              </motion.a>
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

        <Problem />

        <Stats />

        <section id="scene" className="scene" ref={sceneRef}>
          <div className="wrap ss-wrap">
            <LiveEventConsole progress={progress} playing={playing} recordHref={LIVE} />
            <p className="scene-note">
              {playing
                ? "Speech becomes the draft while care continues"
                : progress >= 1
                  ? "Replay complete — Confirm sent · hospital acknowledged"
                  : "Scroll here — the call replays itself"}
            </p>
          </div>
        </section>

        <OwnFootage />
        <AskEarlier />

        <Views />

        <section id="product" className="arch">
          <div className="wrap">
            <Reveal>
              <p className="eyebrow">Architecture</p>
              <h2>
                From the scene to a prepared hospital
                <span className="end-dot">.</span>
              </h2>
            </Reveal>
            <Reveal delay={0.1}>
              <ArchitectureFlow />
            </Reveal>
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
                  on call. Eighteen minutes out.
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
                  <strong>18 min</strong>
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

        <Safety />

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
                  <strong>Talk about a pilot</strong>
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
              <a href={LIVE} target="_blank" rel="noreferrer">
                Live demo
              </a>
              <a href={REPO} target="_blank" rel="noreferrer">
                Source code
              </a>
              <a href={`${REPO}/blob/main/docs/ARCHITECTURE.md`} target="_blank" rel="noreferrer">
                Code map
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

      <PilotDialog open={dialog} onClose={closePilot} />
    </div>
  );
}
