import { animate, useInView, useReducedMotion } from "framer-motion";
import { useEffect, useRef, useState } from "react";

type Props = { to: number; prefix?: string; suffix?: string; decimals?: number; duration?: number };

/** A number that counts up once, when it scrolls into view. */
export default function Counter({ to, prefix = "", suffix = "", decimals = 0, duration = 1.6 }: Props) {
  const ref = useRef<HTMLElement>(null);
  const inView = useInView(ref, { once: true, margin: "-10% 0px" });
  const reduce = useReducedMotion();
  const [value, setValue] = useState(reduce ? to : 0);

  useEffect(() => {
    if (!inView || reduce) return;
    const controls = animate(0, to, { duration, ease: "easeOut", onUpdate: setValue });
    return () => controls.stop();
  }, [inView, reduce, to, duration]);

  return (
    <strong ref={ref}>
      {prefix}
      {value.toFixed(decimals)}
      {suffix}
    </strong>
  );
}
