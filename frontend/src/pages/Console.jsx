import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Mic, MicOff, Play } from "lucide-react";
import { api, getUser } from "../api";
import { useCase } from "../hooks/useCase.js";
import { useVoice } from "../hooks/useVoice.js";
import FootagePlayer from "../components/FootagePlayer.jsx";
import ArrivalDialog from "../components/ArrivalDialog.jsx";
import ackUrl from "../assets/ack.mp3";
import "./console.css";

const VITALS = { HR: ["HR", "bpm"], SpO2: ["SpO₂", "%"], NIBP: ["BP", "mmHg"], RR: ["RR", "/min"], TEMP: ["Temp", "°C"] };
const mmss = (t) => `${String(Math.floor(t / 60)).padStart(2, "0")}:${String(Math.floor(t % 60)).padStart(2, "0")}`;
const clockOf = (iso) => (iso ? new Date(iso).toLocaleTimeString([], { hour12: false }) : "");

function speak(text, video) {
  try {
    speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = /[ऀ-ॿ]/.test(text) ? "hi-IN" : "en-US";
    u.rate = 1.05;
    // Duck the scene audio while the earpiece talks.
    if (video) video.volume = 0.2;
    u.onend = u.onerror = () => video && (video.volume = 1);
    speechSynthesis.speak(u);
  } catch {
    /* no speech synthesis */
  }
}

const words = (s) => new Set(s.toLowerCase().match(/[a-z]{4,}/g) || []);
function novel(list) {
  // Drop observations that only reword the previous one.
  const out = [];
  for (const o of list) {
    const a = words(o.text);
    const same = out.slice(-3).some((p) => {
      const b = words(p.text);
      const both = [...a].filter((w) => b.has(w)).length;
      return both / Math.max(1, new Set([...a, ...b]).size) > 0.25;
    });
    if (!same) out.push(o);
  }
  return out;
}

export default function Console() {
  const user = "ravi"; // the unit console is always the medic's
  const { caseData, scenario, error, refresh } = useCase(user);
  const [started, setStarted] = useState(false);
  const [runId, setRunId] = useState(0);
  const [time, setTime] = useState(0);
  const [track, setTrack] = useState({ frames: [], observations: [] });
  const [speech, setSpeech] = useState([]);
  const [causes, setCauses] = useState([]);
  const [spoken, setSpoken] = useState([]);
  const [thinking, setThinking] = useState(false);
  const [log, setLog] = useState([]);
  const [options, setOptions] = useState([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [source, setSource] = useState(null);
  const [frame, setFrame] = useState(null);
  const player = useRef(null);
  const feed = useRef(null);
  const timeRef = useRef(0);
  const ackSpoken = useRef(null);
  const askedFor = useRef("");

  const clip = caseData?.clip || scenario?.playlist?.[0] || "final.mp4";
  const clipMeta = (scenario?.clips || []).find((c) => c.name === clip);
  const incident = scenario?.incident_id || caseData?.incident_id || "vb-stroke";
  // Only the tab that started this run reacts to it; an older console left open stays quiet.
  const mySession = useRef(null);
  const live = started && caseData?.session === mySession.current && !["standby", "sensing", undefined].includes(caseData?.unit?.state);

  useEffect(() => {
    if (!scenario) return;
    setTrack({ frames: [], observations: [] });
    setSpeech([]);
    setSpoken([]);
    api(`/api/live/facts?clip=${encodeURIComponent(clip)}`).then((r) => setSpoken(r.facts || [])).catch(() => {});
    api(`/api/live/track?clip=${encodeURIComponent(clip)}`).then(setTrack).catch(() => {});
    api(`/api/live/speech?clip=${encodeURIComponent(clip)}`).then((r) => setSpeech(r.lines || [])).catch(() => {});
  }, [clip, incident, !!scenario]); // eslint-disable-line

  const lengthRef = useRef(46);
  lengthRef.current = scenario?.duration_seconds || 46;

  const onTime = useCallback((t) => {
    const r = Math.round(Math.min(t, lengthRef.current) * 10) / 10;
    timeRef.current = r;
    setTime(r);
  }, []);

  const boxes = useMemo(() => {
    let found = [];
    for (const f of track.frames) {
      if (f.t > time) break;
      found = f.boxes;
    }
    return found;
  }, [track, time]);

  const said = speech.filter((l) => live && l.t <= time);
  const caption = said.filter((l) => time <= l.end + 0.8).slice(-1)[0];
  // A fact appears the moment its sentence has been said.
  const picked = live ? spoken.filter((f) => f.end <= time) : [];
  const mark = (line) => {
    const shown = line.words.filter((w) => w.t <= time);
    return shown.map((w, n) => (picked.some((f) => w.t >= f.start && w.t < f.end) ? <mark key={n}>{w.w}</mark> : w.w));
  };
  const observations = useMemo(() => novel(track.observations), [track]);
  const seen = live ? observations.filter((o) => o.t <= time) : [];

  const sections = caseData?.sheet?.sections || [];
  const lines = sections.flatMap((s) => s.lines || []);
  const known = (id) => lines.find((l) => l.id === id && !l.unknown);
  const vitals = lines.filter((l) => VITALS[l.id]);
  const notes = lines.filter((l) => !VITALS[l.id] && !["identity", "presentation", "destination", "eta"].includes(l.id));
  const gotVitals = vitals.filter((l) => !l.unknown);

  const readings = (caseData?.snapshots || []).filter((s) => Object.values(s.fields || {}).some((f) => f?.value && f.value !== "Unknown"));

  const feedItems = [
    ...said.map((l) => ({ t: l.t, kind: "said", who: l.speaker, line: l })),
    ...seen.map((o) => ({ t: o.t, kind: "seen", who: "Camera", text: o.text })),
    ...readings.slice(0, 1).map((s) => ({
      t: Number(s.source_timestamp_seconds),
      kind: "read",
      who: "Monitor",
      text: Object.entries(s.fields)
        .filter(([k, f]) => VITALS[k] && f?.value && f.value !== "Unknown")
        .map(([k, f]) => `${VITALS[k][0]} ${f.value}`)
        .join(" · "),
    })),
    ...log,
  ].sort((a, b) => a.t - b.t);

  useEffect(() => {
    feed.current?.scrollTo({ top: feed.current.scrollHeight, behavior: "smooth" });
  }, [feedItems.length, Math.floor(time)]); // eslint-disable-line

  // Decision support: re-run when what has actually been captured changes.
  const facts = live
    ? [
        ...(known("identity") ? [`Patient: ${known("identity").text}`] : []),
        ...said.filter((l) => time >= l.end).map((l) => `Heard: ${l.en || l.text}`),
        ...gotVitals.map((l) => `${l.label}: ${l.text}`),
        ...seen.map((o) => `Seen: ${o.text}`).slice(0, 3),
      ]
    : [];
  const factKey = `${said.filter((l) => time >= l.end).length}|${gotVitals.map((l) => l.text).join()}`;
  useEffect(() => {
    if (!live || factKey === "0|" || factKey === askedFor.current) return;
    askedFor.current = factKey;
    setThinking(true);
    api("/api/live/insight", { method: "POST", body: { lines: facts }, user })
      .then((r) => r.causes?.length && setCauses(r.causes))
      .catch(() => {})
      .finally(() => setThinking(false));
  }, [factKey, live]); // eslint-disable-line

  const say = useCallback((text, silent = false) => {
    setLog((l) => [...l, { t: timeRef.current, kind: "fhos", who: "FHOS", text }]);
    if (!silent) speak(text, player.current?.getVideo?.());
  }, []);

  const voiceRef = useRef(null);
  async function run(text, silent = false) {
    const msg = text.trim();
    if (!msg) return;
    setDraft("");
    setLog((l) => [...l, { t: timeRef.current, kind: "you", who: "You", text: msg }]);
    setBusy(true);
    try {
      let res = await api("/api/live/command", { method: "POST", body: { text: msg }, user });
      if (!res.reply) {
        const a = await api("/api/ask", { method: "POST", body: { message: msg, played_through_seconds: timeRef.current }, user });
        res = { reply: a.reply || a.result?.observation || "I did not catch that." };
        const r = a.result || {};
        if (r.source_timestamp_seconds != null) setFrame({ t: r.source_timestamp_seconds, box: r.bbox });
      }
      if (res.options) setOptions(res.options);
      if (res.selected || res.awaiting) setOptions([]);
      if (res.awaiting || res.options?.length) voiceRef.current?.arm();
      say(res.reply, silent);
      await refresh();
    } catch (e) {
      say(String(e.message || e));
    } finally {
      setBusy(false);
    }
  }
  const voice = useVoice({ lang: incident === "goa-crash" ? "hi-IN" : "en-US", onCommand: run });
  voiceRef.current = voice;

  // Exchange spoken in the footage: transcribe each medic line as it ends and act on it, in order.
  const dialogue = clipMeta?.dialogue || [];
  const talking = live ? dialogue.find((c) => time >= c.t && time <= c.end + 0.2) : null;
  const heardCues = useRef(new Set());
  const queue = useRef(Promise.resolve());
  const runRef = useRef(run);
  runRef.current = run;
  useEffect(() => {
    if (!live) return;
    for (const c of dialogue) {
      if (c.speaker !== "medic" || time < c.end || heardCues.current.has(c.t)) continue;
      heardCues.current.add(c.t);
      queue.current = queue.current
        .then(() => api(`/api/live/hear?clip=${encodeURIComponent(clip)}&start=${c.t}&end=${c.end}`))
        .then((r) => r.text && runRef.current(r.text, true))
        .catch((e) => console.warn("dialogue", e));
    }
  }, [time, live]); // eslint-disable-line

  const published = (caseData?.versions || []).find((v) => v.version === caseData?.published_version);
  const prepared = [...(caseData?.versions || [])].reverse().find((v) => v.status === "prepared");
  const alert = (caseData?.alerts || []).find((a) => a.version === published?.version);
  const bay = caseData?.bay_task;
  const dest = caseData?.destination;
  const facility = (scenario?.facilities || []).find((f) => f.id === dest?.facility_id);

  useEffect(() => {
    if (alert?.status === "acknowledged" && ackSpoken.current !== alert.id) {
      ackSpoken.current = alert.id;
      if (clipMeta?.dialogue?.length) {
        new Audio(ackUrl).play().catch(() => {});
        say(`${alert.acknowledged_by?.split(" ")[0] || "Hospital"} has acknowledged.`, true);
      } else {
        say(`${facility?.short || "Hospital"} has acknowledged.`);
      }
    }
  }, [alert?.status]); // eslint-disable-line

  const dispatchSaid = useRef(null);
  useEffect(() => {
    if (!caseData) return;
    const incoming = (caseData.command?.messages || []).filter((m) => m.from === "dispatch");
    // Messages already there when the page opens are not read out again.
    if (dispatchSaid.current !== null && incoming.length > dispatchSaid.current) say(`Dispatch: ${incoming.at(-1).text}`);
    dispatchSaid.current = incoming.length;
  }, [caseData]); // eslint-disable-line

  const onActivateSense = useCallback(
    async ({ clip: c, time: at, grabFrame }) => {
      try {
        await api("/api/unit/state", { method: "POST", body: { state: "sensing", reason: "motion+audio" }, user });
        const res = await api("/api/unit/confirm-activation", {
          method: "POST",
          body: { clip: c, timestamp_seconds: at || 2, image_base64: grabFrame?.() || "" },
          user,
        });
        if (res.activate) say("FHOS active. Recording.");
        await refresh();
      } catch (e) {
        console.warn(e);
      }
    },
    [refresh, say, user],
  );

  const post = useCallback(
    (url, body) => api(url, { method: "POST", body, user }).then(refresh).catch((e) => console.warn(url, e)),
    [refresh, user],
  );
  const onAutoSnapshot = useCallback((p) => post("/api/snapshots", p), [post]);
  const onCrewAudioWindow = useCallback(
    ({ clip: c, start, end, noisy }) => post("/api/footage/transcribe", { clip: c, start_seconds: start, end_seconds: end, noisy, kind: "crew" }),
    [post],
  );
  const onWitnessWindow = useCallback(
    ({ clip: c, start, end, noisy }) => post("/api/footage/transcribe", { clip: c, start_seconds: start, end_seconds: end, noisy, kind: "witness" }),
    [post],
  );

  function clearRun() {
    setLog([]);
    setCauses([]);
    setOptions([]);
    setSource(null);
    setFrame(null);
    setTime(0);
    askedFor.current = "";
    heardCues.current = new Set();
    queue.current = Promise.resolve();
    speechSynthesis?.cancel();
  }

  async function begin() {
    mySession.current = (await api("/api/case/reset", { method: "POST", user })).session;
    await api("/api/clip", { method: "POST", body: { clip: scenario?.playlist?.[0] || "final.mp4" }, user });
    clearRun();
    await refresh();
    setRunId((n) => n + 1);
    setStarted(true);
  }

  // Opened from the command center's incoming-feed notice: start the feed straight away.
  const autoStarted = useRef(false);
  useEffect(() => {
    if (!scenario || autoStarted.current || !new URLSearchParams(window.location.search).has("live")) return;
    autoStarted.current = true;
    window.history.replaceState(null, "", "/console"); // a reload must not reset the case again
    begin();
  }, [!!scenario]); // eslint-disable-line

  const steps = [
    { label: "Sent", at: alert?.sent_at, detail: published && `Report v${published.version} · ETA ${published.eta_minutes} min` },
    { label: "Acknowledged", at: alert?.acknowledged_at, detail: alert?.acknowledged_by },
    { label: "Bay ready", at: bay?.ready_at, detail: bay?.assigned_to && `${bay.assigned_role}: ${bay.assigned_to}` },
  ];

  return (
    <div className="cx">
      <ArrivalDialog alert={alert} facility={facility} version={published?.version} />
      <header className="cx-top">
        <strong className="brand"><img src="/logo.png" alt="FHOS" /></strong>
        <span className="cx-patient">{caseData?.patient_label}</span>
        <span className={`cx-state ${live ? "on" : ""}`}>{live ? `Recording ${mmss(time)}` : "Standby"}</span>
        <a href="/hospital" target="_blank" rel="noreferrer">
          Hospital
        </a>
        <a href="/dispatch" target="_blank" rel="noreferrer">
          Command center
        </a>
      </header>
      {error && <p className="cx-error">{error}</p>}

      <main className="cx-main">
        <section className="cx-col cx-stage-col">
          <div className="cx-stage">
            {started ? (
              <FootagePlayer
                key={runId}
                ref={player}
                playlist={[clip]}
                clip={clip}
                clipMeta={clipMeta}
                unit={caseData?.unit}
                onTime={onTime}
                onActivateSense={onActivateSense}
                onAutoSnapshot={onAutoSnapshot}
                onWitnessWindow={onWitnessWindow}
                onCrewAudioWindow={onCrewAudioWindow}
              />
            ) : (
              <button type="button" className="cx-play" aria-label="Play bodycam" onClick={begin}>
                <Play size={32} />
              </button>
            )}
            {live &&
              boxes.filter((b) => b.kind !== "responder_hands").map((b, i) => (
                <div
                  key={`${b.kind}-${i}`}
                  className={`cx-box ${b.kind}`}
                  style={{
                    left: `${b.box[0] * 100}%`,
                    top: `${b.box[1] * 100}%`,
                    width: `${(b.box[2] - b.box[0]) * 100}%`,
                    height: `${(b.box[3] - b.box[1]) * 100}%`,
                  }}
                >
                  <span>{b.label}</span>
                </div>
              ))}
            {live && gotVitals.length > 0 && (
              <div className="cx-hud">
                {gotVitals.map((l) => (
                  <span key={l.id}>
                    {VITALS[l.id][0]} <b>{String(l.text).replace(`${l.id} `, "")}</b>
                  </span>
                ))}
              </div>
            )}
            {frame && (
              <button type="button" className="cx-frame" onClick={() => setFrame(null)} aria-label="Close source frame">
                <span className="cx-frame-img">
                  <img src={`/api/frame?clip=${encodeURIComponent(clip)}&t=${frame.t}`} alt="Source frame" />
                  {frame.box?.length === 4 && frame.box[0] + frame.box[2] <= 1.02 && frame.box[1] + frame.box[3] <= 1.02 && (
                    <i style={{ left: `${frame.box[0] * 100}%`, top: `${frame.box[1] * 100}%`, width: `${frame.box[2] * 100}%`, height: `${frame.box[3] * 100}%` }} />
                  )}
                </span>
                <small>Source frame · {mmss(frame.t)} · tap to close</small>
              </button>
            )}
            {talking && (
              <div className={`cx-talk ${talking.speaker}`} role="status">
                <span className="cx-wave" aria-hidden="true">
                  <i /><i /><i /><i /><i />
                </span>
                <div>
                  <b>{talking.speaker === "fhos" ? "FHOS" : "Medic to FHOS"}</b>
                  <p>{talking.text}</p>
                </div>
              </div>
            )}
            {caption && !talking && (
              <p className="cx-caption">
                {caption.words.filter((w) => w.t <= time).slice(-12).map((w) => w.w).join("")}
              </p>
            )}
          </div>

          <form
            className="cx-cmd"
            onSubmit={(e) => {
              e.preventDefault();
              run(draft);
            }}
          >
            <button type="button" className={`cx-mic ${voice.listening ? "on" : ""}`} onClick={voice.toggle} aria-pressed={voice.listening}>
              {voice.listening ? <Mic size={18} /> : <MicOff size={18} />}
              {voice.listening ? "Listening for “Hey FHOS”" : "Turn on earpiece"}
            </button>
            <input
              aria-label="Ask FirstHandOS"
              value={voice.heard || draft}
              onChange={(e) => setDraft(e.target.value)}
              placeholder="Hey FHOS, find a stroke hospital nearby"
            />
            {busy && <span className="cx-dim">Working…</span>}
          </form>
          {voice.problem && <p className="cx-error">{voice.problem}</p>}
          {options.length > 0 && (
            <div className="cx-options">
              {options.map((o) => (
                <button key={o.id} type="button" onClick={() => run(`Select ${o.name}`)}>
                  <strong>{o.name}</strong>
                  <span>
                    {o.minutes} min · {o.status?.ed_beds} ED beds · CT {o.status?.ct}
                  </span>
                </button>
              ))}
            </div>
          )}
          <div className="cx-card cx-causes">
            <h3>
              Possible causes <small>{thinking ? "updating…" : "AI suggestion for the clinician"}</small>
            </h3>
            {causes.length === 0 && <p className="cx-dim cx-pad">Waiting for clinical findings.</p>}
            {causes.map((c) => (
              <div key={c.name} className="cx-cause">
                <div>
                  <strong>{c.name}</strong>
                  <span className={c.likelihood.replace(" ", "-")}>{c.likelihood}</span>
                </div>
                {c.supports.length > 0 && <p>For: {c.supports.join(" · ")}</p>}
                {c.check.length > 0 && <p className="cx-dim">Check: {c.check.join(" · ")}</p>}
              </div>
            ))}
          </div>
        </section>

        <section className="cx-col">
          <div className="cx-card cx-grow">
            <h3>Live record</h3>
            <div className="cx-feed" ref={feed}>
              {feedItems.length === 0 && <p className="cx-dim">Speech, observations and readings appear here as they happen.</p>}
              {feedItems.map((i, n) => (
                <div key={`${i.kind}-${i.t}-${n}`} className={`cx-item ${i.kind}`}>
                  <time>{mmss(i.t)}</time>
                  <b>{i.who}</b>
                  <p>
                    {i.line ? mark(i.line) : i.text}
                    {i.line?.en && time >= i.line.end && <em>{i.line.en}</em>}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </section>

        <section className="cx-col">
          <div className="cx-card cx-grow cx-scroll">
            <h3>
              Patient report{" "}
              <small>
                {live && gotVitals.length === 0 && clipMeta?.monitor_window && time >= clipMeta.monitor_window.start + 5
                  ? "reading monitor…"
                  : published ? `sent v${published.version}` : prepared ? `draft v${prepared.version}` : "building"}
              </small>
            </h3>
            <div className="cx-vitals">
              {Object.entries(VITALS).map(([id, [name, unit]]) => {
                const l = vitals.find((v) => v.id === id);
                const has = l && !l.unknown;
                return (
                  <button key={id} type="button" disabled={!has || !l.source_chip?.clip} onClick={() => setSource(l.source_chip)}>
                    <span>{name}</span>
                    <b className={has ? "" : "none"}>{has ? String(l.text).replace(`${id} `, "").replace(/\s*\(.*\)/, "") : "—"}</b>
                    <small>{unit}</small>
                  </button>
                );
              })}
            </div>
            {source && (
              <video
                key={`${source.clip}${source.timestamp}`}
                className="cx-source"
                controls
                autoPlay
                muted
                src={`/media/footage/${source.clip}#t=${source.timestamp || 0}`}
                onClick={() => setSource(null)}
              />
            )}
            {picked.length > 0 && (
              <ul className="cx-heard">
                <li className="cx-heard-title">From crew speech</li>
                {picked.map((f) => (
                  <li key={`${f.label}${f.end}`} data-fact={f.label} title={f.quote} onClick={() => player.current?.seek(f.start)}>
                    <small>
                      {f.label} · {mmss(f.start)}
                    </small>
                    <b>{f.value}</b>
                  </li>
                ))}
              </ul>
            )}
            <dl>
              <dt>Presentation</dt>
              <dd>
                {seen.length === 0 && <span className="cx-dim">Not yet observed</span>}
                {seen.slice(-3).map((o) => (
                  <span key={o.t} className="cx-new">
                    {o.text}
                  </span>
                ))}
              </dd>
              {notes.filter((l) => !(live && spoken.length && ["FAST", "care"].includes(l.id))).map((l) => (
                <div key={l.id} className="cx-row">
                  <dt>{l.label}</dt>
                  <dd className={l.unknown ? "cx-unknown" : "cx-new"} key={l.text}>
                    {l.unknown ? "Unknown" : l.text.replace(/^onset /, "")}
                  </dd>
                </div>
              ))}
            </dl>
          </div>
          <div className="cx-card cx-send">
            <h3>Pre-alert {facility && <small>{facility.name}</small>}</h3>
            {!facility && <p className="cx-dim cx-pad">No hospital selected.</p>}
            {facility && (
              <ol>
                {steps.map((s) => (
                  <li key={s.label} className={s.at ? "done" : ""}>
                    <b>{s.label}</b>
                    <span>{s.at ? [clockOf(s.at), s.detail].filter(Boolean).join(" · ") : "Waiting"}</span>
                  </li>
                ))}
              </ol>
            )}
            {prepared && <p className="cx-await">Draft v{prepared.version} waiting. Say “confirm” to send or “hold” to stop.</p>}
          </div>
        </section>
      </main>
    </div>
  );
}
