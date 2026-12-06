import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { useEffect, useRef, useState, type MouseEvent } from "react";
import Reveal from "./Reveal";

const VIEWS = [
  {
    id: "crew",
    tab: "Crew",
    title: "The report writes itself while they work",
    text: "Camera boxes and vitals, crew speech with facts highlighted, the patient report and a voice pre-alert with Sent and Acknowledged.",
    bullets: ["Boxes follow the patient and monitor", "Facts link to their moment", "Possible causes for the clinician"],
    src: "/shots/crew.jpg",
    alt: "Crew console with camera view, live record and patient report",
  },
  {
    id: "command",
    tab: "Command",
    title: "Every unit, every hospital, one map",
    text: "Diversion, a suggested reroute with the reason, the crew channel, and a timeline from unit active to new hospital alerted.",
    bullets: ["Hospital status at a glance", "Reroute needs two yeses", "Phone GPS or a route playback"],
    src: "/shots/command.jpg",
    alt: "Command center with map, reroute suggestion and case timeline",
  },
  {
    id: "hospital",
    tab: "Hospital",
    title: "The hospital gets it before the doors open",
    text: "A numbered report with vitals and unknowns. The team accepts that exact version, then a nurse marks the bay ready.",
    bullets: ["Accept that exact version", "Unknowns shown, not hidden", "Bay ready is a separate step"],
    src: "/shots/hospital.jpg",
    alt: "Incoming patient alert at the receiving hospital",
  },
] as const;

const ROTATE_MS = 6000;

export default function Views() {
  const reduce = useReducedMotion();
  const [index, setIndex] = useState(0);
  const [paused, setPaused] = useState(false);
  const [round, setRound] = useState(0);
  const shot = useRef<HTMLImageElement>(null);
  const view = VIEWS[index];

  useEffect(() => {
    if (reduce || paused) return;
    const id = window.setTimeout(() => setIndex((i) => (i + 1) % VIEWS.length), ROTATE_MS);
    return () => window.clearTimeout(id);
  }, [index, round, paused, reduce]);

  const choose = (i: number) => {
    setIndex(i);
    setRound((r) => r + 1);
  };

  const tilt = (e: MouseEvent<HTMLDivElement>) => {
    if (reduce || !shot.current) return;
    const r = e.currentTarget.getBoundingClientRect();
    const x = (e.clientX - r.left) / r.width - 0.5;
    const y = (e.clientY - r.top) / r.height - 0.5;
    shot.current.style.transform = `perspective(1100px) rotateY(${x * 7}deg) rotateX(${-y * 6}deg) scale(1.015)`;
  };
  const untilt = () => {
    if (shot.current) shot.current.style.transform = "";
  };

  return (
    <section id="views" className="views" onMouseEnter={() => setPaused(true)} onMouseLeave={() => setPaused(false)}>
      <div className="wrap">
        <Reveal>
          <p className="eyebrow">One incident · three connected views</p>
          <h2>
            The same case, for everyone who needs it
            <span className="end-dot">.</span>
          </h2>
        </Reveal>
        <div className="views-tabs" role="tablist" aria-label="Product views">
          {VIEWS.map((v, i) => (
            <button
              key={v.id}
              type="button"
              role="tab"
              aria-selected={i === index}
              className={i === index ? "on" : ""}
              onClick={() => choose(i)}
            >
              {v.tab}
              {i === index && !reduce && !paused && (
                <i key={`${index}-${round}`} className="views-progress" style={{ animationDuration: `${ROTATE_MS}ms` }} />
              )}
            </button>
          ))}
        </div>
        <AnimatePresence mode="wait">
          <motion.div
            key={view.id}
            className={`views-body views-${view.id}`}
            role="tabpanel"
            initial={{ opacity: 0, y: 18 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -12 }}
            transition={{ duration: 0.35 }}
          >
            <div className="views-copy">
              <h3>{view.title}</h3>
              <p>{view.text}</p>
              <ul>
                {view.bullets.map((b, i) => (
                  <motion.li
                    key={b}
                    initial={reduce ? false : { opacity: 0, x: -14 }}
                    animate={{ opacity: 1, x: 0 }}
                    transition={{ delay: 0.25 + i * 0.12 }}
                  >
                    {b}
                  </motion.li>
                ))}
              </ul>
            </div>
            <div className="views-stage" onMouseMove={tilt} onMouseLeave={untilt}>
              <img ref={shot} className="views-shot" src={view.src} alt={view.alt} loading="lazy" />
            </div>
          </motion.div>
        </AnimatePresence>
      </div>
    </section>
  );
}
