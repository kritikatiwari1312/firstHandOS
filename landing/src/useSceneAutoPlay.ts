import { useEffect, useRef, useState } from "react";

const SCENE_DURATION_MS = 14000;

/** Plays the live-event console once, when its section first scrolls into view. */
export function useSceneAutoPlay(reduce: boolean | null) {
  const ref = useRef<HTMLElement>(null);
  const [progress, setProgress] = useState(0);
  const [playing, setPlaying] = useState(false);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (reduce) return;

    let frame = 0;
    let start = 0;
    let begun = false;

    const tick = (now: number) => {
      if (!start) start = now;
      const p = Math.min(1, (now - start) / SCENE_DURATION_MS);
      setProgress(p);
      if (p < 1) frame = requestAnimationFrame(tick);
      else setPlaying(false);
    };

    const observer = new IntersectionObserver(
      ([entry]) => {
        if (!entry?.isIntersecting || begun) return;
        begun = true;
        setPlaying(true);
        frame = requestAnimationFrame(tick);
      },
      { threshold: 0.28, rootMargin: "0px 0px -12% 0px" },
    );
    observer.observe(el);

    return () => {
      observer.disconnect();
      cancelAnimationFrame(frame);
    };
  }, [reduce]);

  return { ref, progress: reduce ? 1 : progress, playing };
}
