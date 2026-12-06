import { motion, useInView, useReducedMotion } from "framer-motion";
import { useRef } from "react";
import Reveal from "./Reveal";

/** The evidence trail: a question about an earlier moment is answered with the frame it came from. */
export default function AskEarlier() {
  const ref = useRef<HTMLDivElement>(null);
  const seen = useInView(ref, { once: true, margin: "-20% 0px" });
  const reduce = useReducedMotion();
  const show = seen || !!reduce;
  const step = (delay: number) => ({
    initial: reduce ? false : { opacity: 0, y: 14 },
    animate: show ? { opacity: 1, y: 0 } : undefined,
    transition: { delay, duration: 0.5 },
  });

  return (
    <section id="evidence" className="evidence">
      <div className="wrap evidence-grid" ref={ref}>
        <div>
          <Reveal>
            <p className="eyebrow">Evidence, not a summary</p>
            <h2>
              Ask what happened earlier. It shows you the frame
              <span className="end-dot">.</span>
            </h2>
            <p className="lede">
              Every filed fact links back to its moment in the footage. The medic can ask about the
              past, and the hospital can check a claim against what the camera actually saw.
            </p>
          </Reveal>
          <ul className="evidence-points">
            <li>
              <strong>Source on every fact.</strong> Facts carry the time they were heard or seen.
            </li>
            <li>
              <strong>Unknown stays Unknown.</strong> Missing facts are never filled in to look
              complete.
            </li>
            <li>
              <strong>Hindi and English.</strong> Hindi witness statements are transcribed and
              translated, with the original kept.
            </li>
          </ul>
        </div>

        <div className="evidence-demo">
          <motion.p className="chat-q" {...step(0.1)}>
            “What did the monitor show earlier?”
          </motion.p>
          <motion.p className="chat-a" {...step(0.9)}>
            Heart rate 88, SpO₂ 96%, blood pressure 178/102, respiratory rate 18.
          </motion.p>
          <motion.figure className="frame" {...step(1.7)}>
            <img src="/shots/frame.jpg" alt="Source frame: the patient monitor at 00:45" loading="lazy" />
            <span className="frame-tag">Source frame · 00:45</span>
            <span className="frame-scan" aria-hidden />
            <span className="frame-box" aria-hidden />
            <figcaption>Footage is a staged exercise with AI-generated segments.</figcaption>
          </motion.figure>
        </div>
      </div>
    </section>
  );
}
