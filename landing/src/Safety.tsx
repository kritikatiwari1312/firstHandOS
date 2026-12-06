import { motion, useInView, useReducedMotion } from "framer-motion";
import { useRef, type MouseEvent, type ReactNode } from "react";
import Reveal from "./Reveal";

const CHAIN = [
  { who: "Gemini", does: "Suggests", note: "Reads, drafts, proposes. Never sends.", ai: true },
  { who: "Crew", does: "Approves the draft", note: "One numbered version, read back." },
  { who: "Dispatch", does: "Approves a reroute", note: "Only when a hospital is diverted." },
  { who: "Hospital", does: "Accepts that version", note: "The exact one that was sent." },
  { who: "Nurse", does: "Marks the bay ready", note: "A separate step, never assumed." },
] as const;

type Guard = { title: string; text: string; visual: ReactNode };

const GUARDS: Guard[] = [
  {
    title: "Never guesses",
    text: "If it was not heard or clearly seen, the report says Unknown. Nothing is filled in to look complete.",
    visual: (
      <div className="gv gv-unknown">
        <span>Last seen well</span>
        <b>Unknown</b>
      </div>
    ),
  },
  {
    title: "Never sends the wrong version",
    text: "A replaced draft is refused. A late acknowledgment of an old version cannot overwrite the new one.",
    visual: (
      <div className="gv gv-version">
        <s>v2</s>
        <i>refused</i>
        <b>v3 sent</b>
      </div>
    ),
  },
  {
    title: "Never alerts twice",
    text: "A tap repeated by a shaky connection returns the first result. One approval, one alert.",
    visual: (
      <div className="gv gv-once">
        <span />
        <span />
        <b>1 alert</b>
      </div>
    ),
  },
  {
    title: "Never mixes patients",
    text: "Every visitor gets a private case. Shared links cannot see or change anyone else's run.",
    visual: (
      <div className="gv gv-private">
        <span>Case A</span>
        <span>Case B</span>
      </div>
    ),
  },
];

function spot(e: MouseEvent<HTMLElement>) {
  const r = e.currentTarget.getBoundingClientRect();
  e.currentTarget.style.setProperty("--mx", `${e.clientX - r.left}px`);
  e.currentTarget.style.setProperty("--my", `${e.clientY - r.top}px`);
}

export default function Safety() {
  const reduce = useReducedMotion();
  const chain = useRef<HTMLOListElement>(null);
  const seen = useInView(chain, { once: true, margin: "-15% 0px" });
  const on = seen || !!reduce;

  return (
    <section id="safety" className="safety">
      <div className="wrap">
        <Reveal>
          <p className="eyebrow light">Safety by design</p>
          <h2>
            Nobody is skipped. Nothing is guessed
            <span className="end-dot">.</span>
          </h2>
          <p className="lede">
            Gemini does the reading and drafting. People make every medical and destination
            decision, and each hand-off is checked by the system, not left to habit.
          </p>
        </Reveal>

        <ol className="chain" ref={chain} aria-label="Who decides what">
          {CHAIN.map((c, i) => (
            <motion.li
              key={c.who}
              className={"ai" in c ? "chain-step is-ai" : "chain-step"}
              initial={reduce ? false : { opacity: 0, y: 24 }}
              animate={on ? { opacity: 1, y: 0 } : undefined}
              transition={{ delay: i * 0.18, duration: 0.55 }}
            >
              <span className="chain-dot" aria-hidden>
                {i + 1}
              </span>
              <strong>{c.who}</strong>
              <em>{c.does}</em>
              <small>{c.note}</small>
            </motion.li>
          ))}
        </ol>

        <div className="guards">
          {GUARDS.map((g, i) => (
            <motion.article
              key={g.title}
              className="guard"
              onMouseMove={spot}
              initial={reduce ? false : { opacity: 0, y: 26 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true, margin: "-10% 0px" }}
              transition={{ delay: (i % 2) * 0.1, duration: 0.55 }}
            >
              {g.visual}
              <h3>{g.title}</h3>
              <p>{g.text}</p>
            </motion.article>
          ))}
        </div>

        <p className="safety-note">
          Checked by automated tests on every change. Prototype, not clinically validated.
          Patients, hospitals and capacity are synthetic.
        </p>
      </div>
    </section>
  );
}
