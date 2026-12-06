import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { useEffect, useState } from "react";
import { ALERTS } from "./content";

/** Cycles the three hospital-side signals so the hero shows what happens after Confirm. */
export default function LiveAlerts() {
  const reduce = useReducedMotion();
  const [i, setI] = useState(0);

  useEffect(() => {
    if (reduce) return;
    const id = window.setInterval(() => setI((n) => (n + 1) % ALERTS.length), 2600);
    return () => window.clearInterval(id);
  }, [reduce]);

  const alert = ALERTS[reduce ? ALERTS.length - 1 : i];

  return (
    <div className="live-alerts" aria-live="polite">
      <p className="spot-kicker">Hospital side · live</p>
      <AnimatePresence mode="wait">
        <motion.div
          key={alert.kind}
          className="live-alert"
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -10 }}
          transition={{ duration: 0.35 }}
        >
          <span className="live-dot" aria-hidden />
          <div>
            <strong>{alert.kind}</strong>
            <em>{alert.text}</em>
          </div>
        </motion.div>
      </AnimatePresence>
      <div className="live-steps" aria-hidden>
        {ALERTS.map((a, n) => (
          <span key={a.kind} className={n <= (reduce ? ALERTS.length - 1 : i) ? "on" : ""} />
        ))}
      </div>
    </div>
  );
}
