import { forwardRef, useEffect, useImperativeHandle, useMemo, useRef, useState } from "react";

const FootagePlayer = forwardRef(function FootagePlayer(
  {
    playlist = [],
    clip,
    onClipChange,
    captions = [],
    chapter,
    onActivateSense,
    onTime,
    onAutoSnapshot,
    onWitnessWindow,
    onCrewAudioWindow,
    unit,
    evidence,
    handover,
    seekTo,
    clipMeta,
    sourceLabel,
  },
  ref,
) {
  const videoRef = useRef(null);
  const wrapRef = useRef(null);
  const canvasRef = useRef(null);
  const audioCtxRef = useRef(null);
  const analyserRef = useRef(null);
  const lastSample = useRef(null);
  const lastSharp = useRef(0);
  const activatedRef = useRef(false);
  const snapTimers = useRef(new Set());
  const witnessFired = useRef(false);
  const crewAudioFired = useRef(new Set());
  const recStartMs = useRef(null);
  const [idx, setIdx] = useState(0);
  const [conditions, setConditions] = useState([]);
  const [elapsed, setElapsed] = useState(0);
  const [flash, setFlash] = useState(0);
  const [currentTime, setCurrentTime] = useState(0);
  const [, setTick] = useState(0);

  const sources = playlist.length ? playlist : clip ? [clip] : [];
  const current = clip && sources.includes(clip) ? clip : sources[Math.min(idx, Math.max(sources.length - 1, 0))];

  const snapMarks = useMemo(() => {
    const marks = clipMeta?.auto_snapshots || [];
    return marks.map((m) => ({
      t: Number(m.t),
      reason: m.reason || "periodic",
      why: m.why || m.reason || "Snapshot",
    }));
  }, [clipMeta]);

  const witnessWindow = clipMeta?.witness_window;
  const crewWindows = useMemo(
    () => clipMeta?.crew_audio_windows || (clipMeta?.crew_audio_window ? [clipMeta.crew_audio_window] : []),
    [clipMeta],
  );
  const activateAfter = Number(clipMeta?.activate_after ?? 1.2);

  useImperativeHandle(ref, () => ({
    seek(t) {
      const v = videoRef.current;
      if (v && Number.isFinite(t)) {
        v.currentTime = t;
        v.play().catch(() => {});
      }
    },
    getCurrentTime: () => videoRef.current?.currentTime ?? 0,
    getVideo: () => videoRef.current,
  }));

  useEffect(() => {
    if (clip && sources.includes(clip)) setIdx(sources.indexOf(clip));
  }, [clip]); // eslint-disable-line

  useEffect(() => {
    const v = videoRef.current;
    if (!v || !current) return;
    activatedRef.current = false;
    snapTimers.current = new Set();
    witnessFired.current = false;
    crewAudioFired.current = new Set();
    v.muted = false;
    v.src = `/media/footage/${current}`;
    v.play().catch(() => {
      v.muted = true;
      v.play().catch(() => {});
    });
    onClipChange?.(current);
  }, [current]); // eslint-disable-line

  useEffect(() => {
    if (seekTo == null || !videoRef.current) return;
    videoRef.current.currentTime = seekTo;
  }, [seekTo]);

  useEffect(() => {
    if (unit?.activated_at) {
      const parsed = Date.parse(unit.activated_at);
      recStartMs.current = Number.isFinite(parsed) ? parsed : Date.now();
    } else if (!unit?.state || unit.state === "standby") {
      recStartMs.current = null;
      setElapsed(0);
    }
  }, [unit?.activated_at, unit?.state]);

  useEffect(() => {
    if (!recStartMs.current) return undefined;
    const id = setInterval(() => {
      setElapsed(Math.max(0, (Date.now() - recStartMs.current) / 1000));
      setTick((n) => n + 1);
    }, 250);
    return () => clearInterval(id);
  }, [unit?.activated_at]);

  useEffect(() => {
    const v = videoRef.current;
    const canvas = canvasRef.current;
    if (!v || !canvas) return;
    const ctx = canvas.getContext("2d", { willReadFrequently: true });
    let raf;
    let lastCond = 0;

    const ensureAudio = () => {
      if (audioCtxRef.current || !v) return;
      try {
        const AC = window.AudioContext || window.webkitAudioContext;
        const ctxA = new AC();
        const src = ctxA.createMediaElementSource(v);
        const analyser = ctxA.createAnalyser();
        analyser.fftSize = 512;
        src.connect(analyser);
        analyser.connect(ctxA.destination);
        audioCtxRef.current = ctxA;
        analyserRef.current = analyser;
      } catch {
        /* autoplay / cors */
      }
    };

    const grabJpeg = (w = 480, h = 270) => {
      const c = document.createElement("canvas");
      c.width = w;
      c.height = h;
      c.getContext("2d").drawImage(v, 0, 0, w, h);
      return c.toDataURL("image/jpeg", 0.72).split(",")[1];
    };

    const tick = () => {
      if (v.readyState >= 2) {
        const t = v.currentTime || 0;
        setCurrentTime(t);
        onTime?.(t);

        canvas.width = 96;
        canvas.height = 54;
        ctx.drawImage(v, 0, 0, 96, 54);
        const data = ctx.getImageData(0, 0, 96, 54).data;
        let motion = 0;
        let lum = 0;
        let sharp = 0;
        if (lastSample.current) {
          for (let i = 0; i < data.length; i += 16) {
            motion += Math.abs(data[i] - lastSample.current[i]);
            lum += data[i];
            if (i > 16) sharp += Math.abs(data[i] - data[i - 16]);
          }
          motion /= data.length / 16;
          lum /= data.length / 16;
          sharp /= data.length / 16;
        }
        lastSample.current = data;
        lastSharp.current = sharp;

        let rms = 0;
        if (analyserRef.current) {
          const buf = new Uint8Array(analyserRef.current.frequencyBinCount);
          analyserRef.current.getByteTimeDomainData(buf);
          let sum = 0;
          for (let i = 0; i < buf.length; i++) {
            const x = (buf[i] - 128) / 128;
            sum += x * x;
          }
          rms = Math.sqrt(sum / buf.length);
        } else if (v.currentTime > 0.2) {
          ensureAudio();
        }

        if (performance.now() - lastCond > 400) {
          lastCond = performance.now();
          const next = [];
          if (rms > 0.18) next.push("Siren noise high");
          if (motion > 28) next.push("Camera shaking");
          if (sharp < 4 && t > 1) next.push("Soft focus");
          if (lum > 200) next.push("Glare");
          if (lum < 35) next.push("Low light");
          setConditions(next);
        }

        const isNeg = String(current).includes("street-normal") || clipMeta?.negative;
        if (!activatedRef.current && onActivateSense) {
          if (motion > 14 || t > activateAfter) {
            activatedRef.current = true;
            onActivateSense({
              motion,
              clip: current,
              rms,
              time: t,
              grabFrame: () => grabJpeg(640, 360),
            });
          }
        }

        // Bystander window only when manifest provides one
        if (
          !isNeg &&
          onWitnessWindow &&
          witnessWindow &&
          !witnessFired.current &&
          t >= Number(witnessWindow.start) + 1.5 &&
          t < Number(witnessWindow.end)
        ) {
          witnessFired.current = true;
          onWitnessWindow({
            clip: current,
            start: Number(witnessWindow.start),
            end: Number(witnessWindow.end),
            noisy: /noisy/i.test(String(current)),
          });
        }

        // Crew speech: each manifest window once, after it has played
        for (const w of crewWindows) {
          const key = `${w.start}-${w.end}`;
          if (!isNeg && onCrewAudioWindow && !crewAudioFired.current.has(key) && t >= Number(w.start) + 1) {
            crewAudioFired.current.add(key);
            onCrewAudioWindow({ clip: current, start: Number(w.start), end: Number(w.end), noisy: !!clipMeta?.noisy });
          }
        }

        if (onAutoSnapshot && unit?.state && unit.state !== "standby" && !isNeg) {
          for (const m of snapMarks) {
            const key = `${m.reason}@${m.t}`;
            if (t >= m.t && t < m.t + 0.4 && !snapTimers.current.has(key)) {
              snapTimers.current.add(key);
              setFlash(Date.now());
              onAutoSnapshot({
                timestamp_seconds: Math.round(m.t * 10) / 10,
                clip: current,
                image_base64: grabJpeg(),
                reason: m.reason,
                why: m.why,
                confidence: sharp > 6 ? 0.72 : 0.48,
              });
            }
          }
        }
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [
    current,
    onActivateSense,
    onAutoSnapshot,
    onWitnessWindow,
    onCrewAudioWindow,
    onTime,
    unit?.state,
    snapMarks,
    witnessWindow,
    crewWindows,
    activateAfter,
    clipMeta,
  ]);

  return (
    <div className="footage-wrap" ref={wrapRef}>
      <video
        ref={videoRef}
        playsInline
        muted={false}
        controls={false}
        className="bodycam-video"
        onEnded={() => setIdx((i) => Math.min(i + 1, Math.max(sources.length - 1, 0)))}
      />
      <canvas ref={canvasRef} style={{ display: "none" }} />
      {elapsed > 0 && <span className="rec"><i />REC</span>}
    </div>
  );
});

export default FootagePlayer;
