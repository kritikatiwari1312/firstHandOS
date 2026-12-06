import { motion, useReducedMotion } from "framer-motion";
import Reveal from "./Reveal";
import { LIVE } from "./content";

const STEPS = [
  ["1", "Sign in", "Open the prototype and sign in."],
  ["2", "Drop a clip", "Any body-cam or phone video, up to a minute or two."],
  ["3", "Get a handover", "Facts with timestamps and source frames, ready for a person to approve."],
];

/** Call to action: try the prototype on your own footage. */
export default function OwnFootage() {
  const reduce = useReducedMotion();
  return (
    <section id="try" className="own">
      <div className="own-glow" aria-hidden="true" />
      <div className="wrap own-grid">
        <Reveal>
          <p className="eyebrow own-eyebrow">Your footage, not ours</p>
          <h2>
            Bring your own clip. Watch it turn into a handover<span className="end-dot">.</span>
          </h2>
          <p className="lede">
            The demo case is only the start. Upload a recording and the same pipeline reads it,
            files the facts it can prove, and leaves the rest Unknown.
          </p>
          <ol className="own-steps">
            {STEPS.map(([n, t, d]) => (
              <li key={n}>
                <span>{n}</span>
                <div>
                  <strong>{t}</strong>
                  <p>{d}</p>
                </div>
              </li>
            ))}
          </ol>
          <div className="own-cta">
            <a className="btn own-btn" href={`${LIVE}/own`} target="_blank" rel="noreferrer">
              Test it on your footage →
            </a>
            <span>Uploads need a sign-in. Nothing is sent to a hospital.</span>
          </div>
        </Reveal>
        <a className="own-drop" href={`${LIVE}/own`} target="_blank" rel="noreferrer" aria-label="Open the prototype to upload your footage">
          <div className="own-frame">
            <motion.div
              className="own-scan"
              animate={reduce ? undefined : { top: ["4%", "92%", "4%"] }}
              transition={{ duration: 5, repeat: Infinity, ease: "easeInOut" }}
            />
            {[0, 1, 2].map((i) => (
              <motion.i
                key={i}
                className={`own-box own-box-${i}`}
                animate={reduce ? undefined : { opacity: [0, 1, 1, 0], scale: [0.9, 1, 1, 0.96] }}
                transition={{ duration: 5, repeat: Infinity, delay: i * 1.2 }}
              />
            ))}
            <div className="own-label">
              <b>↗</b> Upload it in the prototype
            </div>
          </div>
          <div className="own-chips">
            <span>mp4 · mov · webm</span>
            <span>Hindi + English</span>
            <span>~$0.04 per clip</span>
          </div>
        </a>
      </div>
    </section>
  );
}
