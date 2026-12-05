import { useEffect, useRef, useState } from "react";

// "Hey FHOS" (said "phos"). Recognisers spell it many ways.
const WAKE = /\b(?:hey|ok|okay)?[ ,]*(?:f\.?h\.?o\.?s\.?|phos|fos|foss|fhose|fause|force|boss)\b[ ,.:!?]*/i;

export function useVoice({ lang = "en-US", onCommand }) {
  const [listening, setListening] = useState(false);
  const [heard, setHeard] = useState("");
  const [problem, setProblem] = useState("");
  const rec = useRef(null);
  const armedUntil = useRef(0);
  const handler = useRef(onCommand);
  handler.current = onCommand;

  useEffect(() => () => rec.current?.abort(), []);

  function stop() {
    const r = rec.current;
    rec.current = null;
    r?.abort();
    setListening(false);
    setHeard("");
  }

  function start() {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) return setProblem("Voice needs Chrome or Edge. Type the command instead.");
    const r = new SR();
    r.lang = lang;
    r.continuous = true;
    r.interimResults = true;
    r.onresult = (ev) => {
      const result = ev.results[ev.results.length - 1];
      const text = result[0].transcript.trim();
      const wake = text.match(WAKE);
      const armed = Date.now() < armedUntil.current;
      if (wake || armed) setHeard(text);
      if (!result.isFinal) return;
      setHeard("");
      const command = wake ? text.slice(wake.index + wake[0].length).trim() : armed ? text : "";
      if (command) {
        armedUntil.current = 0;
        handler.current(command);
      } else if (wake) {
        armedUntil.current = Date.now() + 8000;
        setHeard("Listening…");
      }
    };
    r.onerror = (e) => {
      if (e.error === "no-speech" || e.error === "aborted") return;
      setProblem(`Microphone unavailable (${e.error}). Type the command instead.`);
      stop();
    };
    r.onend = () => {
      if (rec.current === r) r.start();
    };
    rec.current = r;
    setProblem("");
    setListening(true);
    r.start();
  }

  // A reply that asks a question keeps the mic armed so the crew can just answer.
  const arm = () => (armedUntil.current = Date.now() + 12000);

  return { listening, heard, problem, arm, toggle: () => (listening ? stop() : start()) };
}
