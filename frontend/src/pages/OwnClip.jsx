import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import "./console.css";
import "./own.css";

const VITALS = [["HR", "HR", "bpm"], ["SpO2", "SpO₂", "%"], ["BP", "BP", "mmHg"], ["RR", "RR", "/min"], ["TEMP", "Temp", "°C"]];
const REPORT = [["identity", "Identity"], ["location", "Location"], ["onset", "Onset"], ["chief", "Chief complaint"], ["fast", "FAST / neuro"], ["care", "Care so far"], ["destination", "Destination"], ["eta", "ETA"]];
const mmss = (t) => `${String(Math.floor(t / 60)).padStart(2, "0")}:${String(Math.floor(t % 60)).padStart(2, "0")}`;

export default function OwnClip() {
  const [clip, setClip] = useState(null); // {file, url}
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [waited, setWaited] = useState(null);
  const [key, setKey] = useState("");
  const [askKey, setAskKey] = useState(false);
  const [camera, setCamera] = useState(null);
  const [recording, setRecording] = useState(false);
  const [time, setTime] = useState(0);
  const [all, setAll] = useState(false);
  const feed = useRef(null);
  const player = useRef(null);
  const preview = useRef(null);
  const recorder = useRef(null);

  useEffect(() => {
    if (waited === null) return undefined;
    const id = setTimeout(() => setWaited(waited + 1), 1000);
    if (waited === 40) setAskKey(true);
    return () => clearTimeout(id);
  }, [waited]);

  useEffect(() => {
    if (preview.current) preview.current.srcObject = camera;
    return () => camera?.getTracks().forEach((t) => t.stop());
  }, [camera]);

  useEffect(() => () => clip && URL.revokeObjectURL(clip.url), [clip]);

  const choose = (file) => {
    if (!file) return;
    setResult(null);
    setError(file.size > 30 * 1024 * 1024 ? "Keep the clip under 30 MB." : "");
    setClip({ file, url: URL.createObjectURL(file) });
  };

  async function openCamera() {
    setError("");
    try {
      setCamera(await navigator.mediaDevices.getUserMedia({ video: { width: 1280, height: 720 }, audio: true }));
      setClip(null);
      setResult(null);
    } catch {
      setError("The camera or microphone could not be opened. Allow access, or upload a file.");
    }
  }

  function record() {
    const chunks = [];
    const r = new MediaRecorder(camera, { videoBitsPerSecond: 2_000_000 });
    r.ondataavailable = (e) => chunks.push(e.data);
    r.onstop = () => {
      clearTimeout(r.limit);
      setRecording(false);
      setCamera(null);
      choose(new File(chunks, "webcam", { type: r.mimeType }));
    };
    r.limit = setTimeout(() => r.state === "recording" && r.stop(), 59000);
    recorder.current = r;
    r.start();
    setRecording(true);
  }

  async function analyse() {
    setError("");
    setResult(null);
    setWaited(0);
    const body = new FormData();
    body.append("file", clip.file);
    try {
      const res = await fetch("/api/upload", { method: "POST", body, headers: key ? { "X-Gemini-Key": key.trim() } : {} });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        if ([429, 503].includes(res.status) || data.error === "bad_key") setAskKey(true);
        throw new Error(data.message || "Something went wrong. Try again.");
      }
      setResult(data);
      setAll(false);
      setTime(0);
      if (player.current) {
        player.current.currentTime = 0;
        player.current.play().catch(() => setAll(true));
      }
    } catch (e) {
      setError(e.message);
    } finally {
      setWaited(null);
    }
  }

  const seek = (t) => {
    if (!player.current) return;
    player.current.currentTime = t;
    player.current.play().catch(() => {});
  };
  const busy = waited !== null;
  const signOut = () => api("/api/auth/logout", { method: "POST" }).then(() => window.location.assign("/"));

  // The report fills in as the recording plays, like the live console.
  const upto = (rows) => (!result ? [] : all ? rows : rows.filter((r) => r.t <= time));
  const said = upto(result?.transcript || []);
  const facts = upto(result?.facts || []);
  const readings = upto(result?.readings || []);
  const scene = upto(result?.scene || []);
  const field = (name) => {
    const f = result?.report?.[name];
    return f && (all || f.t <= time) ? f : null;
  };
  const latest = Object.fromEntries(readings.map((r) => [r.field, r]));
  const record_ = [
    ...said.map((r) => ({ ...r, kind: "said", who: r.speaker })),
    ...scene.map((r) => ({ ...r, kind: "seen", who: "Camera" })),
    ...readings.map((r) => ({ ...r, kind: "read", who: "Monitor", text: `${r.field} ${r.value}` })),
  ].sort((x, y) => x.t - y.t);
  const caption = !all && said.at(-1) && time - said.at(-1).t < 4 ? said.at(-1).text : "";
  const done = result && (all || time >= result.seconds - 0.5);

  useEffect(() => {
    feed.current?.scrollTo({ top: feed.current.scrollHeight, behavior: "smooth" });
  }, [record_.length]);

  return (
    <div className="cx ow">
      <header className="cx-top">
        <strong className="brand"><img src="/logo.png" alt="FHOS" /></strong>
        <span className="cx-patient">Your own recording</span>
        <span className={`cx-state ${busy || recording ? "on" : ""}`}>{recording ? "Recording" : busy ? `Analysing ${waited}s` : result ? mmss(time) : "Standby"}</span>
        <button type="button" onClick={signOut}>Sign out</button>
      </header>
      <main className="cx-main">
        <section className="cx-col cx-stage-col">
          <div className="cx-stage">
            {camera && <video ref={preview} autoPlay muted playsInline />}
            {!camera && clip && (
              <video ref={player} src={clip.url} controls playsInline onTimeUpdate={(e) => setTime(e.target.currentTime)} onEnded={() => setAll(true)} />
            )}
            {caption && <p className="cx-caption">{caption}</p>}
          </div>
          <div className="cx-card ow-controls">
            <div className="ow-pick">
              <label>
                Upload a clip
                <input type="file" accept="video/*" disabled={busy || recording} onChange={(e) => { setCamera(null); choose(e.target.files[0]); }} />
              </label>
              {!camera && <button type="button" disabled={busy} onClick={openCamera}>Use your webcam</button>}
              {camera && !recording && <button type="button" onClick={record}>Start recording</button>}
              {recording && <button type="button" className="ow-stop" onClick={() => recorder.current.stop()}>Stop recording</button>}
              {clip && !camera && (
                <button type="button" disabled={busy} onClick={analyse}>{busy ? `Analysing… ${waited}s` : "Analyse this clip"}</button>
              )}
              {result && !done && <button type="button" onClick={() => setAll(true)}>Show full report</button>}
            </div>
            <p className="cx-dim">Up to 60 seconds and 30 MB. Do not use real patient footage. The clip is sent to Gemini and deleted from our server once analysed.</p>
            {askKey ? (
              <label className="ow-key">
                Your Gemini API key (optional)
                <input type="password" autoComplete="off" value={key} onChange={(e) => setKey(e.target.value)} />
                <small>Used for your request only. It is not saved or logged.</small>
              </label>
            ) : (
              <button type="button" className="ow-link" onClick={() => setAskKey(true)}>Use my own Gemini key</button>
            )}
            {error && <p className="cx-error" role="alert">{error}</p>}
          </div>
          <div className="cx-card cx-causes">
            <h3>Possible causes <small>AI suggestion for the clinician</small></h3>
            {!(done && result.causes.length) && <p className="cx-dim cx-pad">{done ? "No clinical findings." : "Waiting for clinical findings."}</p>}
            {done && result.causes.map((c) => (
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
              {record_.length === 0 && <p className="cx-dim">Speech, observations and readings appear here as the clip plays.</p>}
              {record_.map((i, n) => (
                <div key={`${i.kind}-${i.t}-${n}`} className={`cx-item ${i.kind}`} onClick={() => seek(i.t)}>
                  <time>{mmss(i.t)}</time>
                  <b>{i.who}</b>
                  <p>{i.text}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        <section className="cx-col">
          <div className="cx-card cx-grow cx-scroll">
            <h3>Patient report <small>{result ? "draft, not sent" : "waiting"}</small></h3>
            <div className="cx-vitals">
              {VITALS.map(([id, name, unit]) => (
                <button key={id} type="button" disabled={!latest[id]} onClick={() => seek(latest[id].t)}>
                  <span>{name}</span>
                  <b className={latest[id] ? "" : "none"}>{latest[id]?.value || "—"}</b>
                  <small>{unit}</small>
                </button>
              ))}
            </div>
            {facts.length > 0 && (
              <ul className="cx-heard">
                <li className="cx-heard-title">From crew speech</li>
                {facts.map((f, n) => (
                  <li key={n} data-fact={f.label} title={f.quote} onClick={() => seek(f.t)}>
                    <small>{f.label} · {mmss(f.t)}</small>
                    <b>{f.value}</b>
                  </li>
                ))}
              </ul>
            )}
            <dl>
              <dt>Presentation</dt>
              <dd>
                {scene.length === 0 && <span className="cx-dim">Not yet observed</span>}
                {scene.slice(-3).map((o) => <span key={o.t} className="cx-new">{o.text}</span>)}
              </dd>
              {REPORT.map(([id, label]) => (
                <div key={id} className="cx-row" onClick={() => field(id) && seek(field(id).t)}>
                  <dt>{label}</dt>
                  <dd className={field(id) ? "cx-new" : "cx-unknown"} key={field(id)?.value || "unknown"}>{field(id)?.value || "Unknown"}</dd>
                </div>
              ))}
            </dl>
          </div>
          <div className="cx-card cx-send">
            <h3>Pre-alert {field("destination") && <small>{field("destination").value}</small>}</h3>
            <ol>
              {["Sent", "Acknowledged", "Bay ready"].map((label) => (
                <li key={label}>
                  <b>{label}</b>
                  <span>Not sent for your own clip</span>
                </li>
              ))}
            </ol>
          </div>
        </section>
      </main>
    </div>
  );
}
