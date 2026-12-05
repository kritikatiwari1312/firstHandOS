import AmbulanceTracker from "../components/AmbulanceTracker.jsx";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, setUser } from "../api";
import "./hospital.css";

// Adult reference ranges, used only to flag values for the receiving team.
const VITALS = {
  HR: { name: "Heart rate", unit: "bpm", ref: "60–100", lo: 60, hi: 100 },
  SpO2: { name: "SpO₂", unit: "%", ref: "94–100", lo: 94, hi: 100 },
  NIBP: { name: "Blood pressure", unit: "mmHg", ref: "90/60–140/90" },
  RR: { name: "Resp. rate", unit: "/min", ref: "12–20", lo: 12, hi: 20 },
  TEMP: { name: "Temperature", unit: "°C", ref: "36.1–37.5", lo: 36.1, hi: 37.5 },
};

function readVital(line) {
  if (line.unknown) return { value: "—", flag: null };
  const value = String(line.text).replace(new RegExp(`^${line.id}\\s+`), "").replace(/\s*%$/, "");
  const nums = value.match(/\d+(\.\d+)?/g)?.map(Number) || [];
  let flag = null;
  if (line.id === "NIBP" && nums.length >= 2) {
    if (nums[0] > 140 || nums[1] > 90) flag = "H";
    else if (nums[0] < 90 || nums[1] < 60) flag = "L";
  } else if (nums.length && VITALS[line.id].lo != null) {
    if (nums[0] > VITALS[line.id].hi) flag = "H";
    else if (nums[0] < VITALS[line.id].lo) flag = "L";
  }
  return { value, flag };
}

const clock = (d) => d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false });

function SourceButton({ chip, onOpen }) {
  if (!chip?.clip) return null;
  return (
    <button type="button" className="hx-source" onClick={() => onOpen(chip)}>
      {chip.kind === "audio" ? "Audio" : "Image"}
    </button>
  );
}

export default function Hospital() {
  const [view, setView] = useState(null);
  const [error, setError] = useState(null);
  const [source, setSource] = useState(null);
  const [now, setNow] = useState(() => new Date());
  const [hospitals, setHospitals] = useState([]);
  // Which receiving desk this is: /hospital?desk=princess-anne
  const desk = new URLSearchParams(window.location.search).get("desk");
  const user = { "princess-anne": "lakshmi", leigh: "kavya", chesapeake: "farhan" }[desk] || "priya";

  const load = () => api("/api/hospital", { user }).then(setView).catch((e) => setError(e.message));

  useEffect(() => {
    setUser(user);
    load();
    api("/api/scenario", { user }).then((r) => setHospitals(r.facilities || [])).catch(() => {});
    const es = new EventSource("/api/events");
    es.onmessage = load;
    const tick = setInterval(() => setNow(new Date()), 1000);
    return () => {
      es.close();
      clearInterval(tick);
    };
  }, []);

  const post = (url, body) => api(url, { method: "POST", body, user }).then(load).catch((e) => setError(e.message));

  const published = view?.published;
  const pendingAlert = (view?.alerts || []).find((a) => a.status === "sent" || a.status === "unanswered");
  const sheet = view?.sheet || published?.sheet;
  const sections = sheet?.sections || [];
  const lines = sections.flatMap((s) => s.lines || []);
  const line = (id) => lines.find((l) => l.id === id);
  const vitals = lines.filter((l) => VITALS[l.id]);
  const changed = new Set(view?.changed_line_ids || []);
  const wc = view?.what_changed;
  const etaChanged = wc?.eta && wc.eta.from !== wc.eta.to ? wc.eta.from : null;
  const sentAt = published?.created_at ? new Date(published.created_at) : null;
  const arrival = sentAt && !Number.isNaN(sentAt.getTime()) ? new Date(sentAt.getTime() + published.eta_minutes * 60000) : null;
  const bayReady = view?.bay_task?.status === "ready";
  const facility = published?.destination?.name || published?.destination?.short || "Emergency department";
  const identity = line("identity");
  const tracked = (view?.alerts || []).find((a) => a.version === published?.version && a.status === "acknowledged");
  const home = hospitals.find((f) => f.id === view?.facility_id);

  const notes = sections
    .map((s) => ({
      ...s,
      lines: (s.lines || []).filter((l) => !VITALS[l.id] && !["identity", "destination", "eta"].includes(l.id)),
    }))
    .filter((s) => s.lines.length);

  return (
    <div className="hx">
      <header className="hx-top">
        <div className="hx-brand">
          <span className="hx-mark" aria-hidden="true">H</span>
          <div>
            <strong>{facility}</strong>
            <span>Emergency Department · Pre-arrival</span>
          </div>
        </div>
        <div className="hx-top-right">
          <time>{clock(now)}</time>
          <Link to="/console">Console</Link>
        </div>
      </header>

      {error && <p className="hx-error">{error}</p>}

      {view?.diverted_away && (
        <div className="hx-diverted" role="status">
          Ambulance rerouted to {view.diverted_away.to_short}. No further action needed.{" "}
          <a href={`/hospital?desk=${view.diverted_away.to_id}`}>View {view.diverted_away.to_short}</a>
        </div>
      )}

      {!published ? (
        <div className="hx-empty">
          <h2>No inbound patients</h2>
          <p>Pre-arrival notifications appear here.</p>
        </div>
      ) : (
        <main className="hx-main">
          <section className={`hx-banner ${pendingAlert ? "pending" : ""}`}>
            <div className="hx-patient">
              <span className="hx-tag">Inbound · EMS pre-alert</span>
              <h1>{identity && !identity.unknown ? identity.text : view.patient_label || "Unidentified patient"}</h1>
              <p>
                Case {view.case_id} · Report v{published.version}
                {sentAt && ` · received ${clock(sentAt)}`}
              </p>
            </div>
            <div className="hx-eta">
              <span>ETA</span>
              <b>
                {etaChanged != null && <s>{etaChanged}</s>}
                {published.eta_minutes}
                <small>min</small>
              </b>
              {arrival && <em>Expected {clock(arrival)}</em>}
            </div>
          </section>

          {tracked && home && (
            <section className="hx-card" style={{ flex: "none" }}>
              <AmbulanceTracker facility={home} since={tracked.acknowledged_at} eta={tracked.eta_minutes} />
            </section>
          )}

          <div className="hx-grid">
            <div className="hx-col">
              {vitals.length > 0 && (
                <section className="hx-card">
                  <h3>Pre-hospital vitals</h3>
                  <table className="hx-vitals">
                    <thead>
                      <tr>
                        <th>Measure</th>
                        <th>Value</th>
                        <th>Flag</th>
                        <th>Adult range</th>
                        <th>Source</th>
                      </tr>
                    </thead>
                    <tbody>
                      {vitals.map((l) => {
                        const { value, flag } = readVital(l);
                        return (
                          <tr key={l.id} className={flag ? "out" : ""}>
                            <td>{VITALS[l.id].name}</td>
                            <td className="hx-num">
                              {value} <small>{l.unknown ? "not obtained" : VITALS[l.id].unit}</small>
                            </td>
                            <td>{flag && <span className="hx-flag">{flag === "H" ? "High" : "Low"}</span>}</td>
                            <td className="hx-dim">{VITALS[l.id].ref}</td>
                            <td>
                              <SourceButton chip={l.source_chip} onOpen={setSource} />
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </section>
              )}

              {notes.map((sec) => (
                <section key={sec.id} className="hx-card">
                  <h3>{sec.label.charAt(0) + sec.label.slice(1).toLowerCase()}</h3>
                  <dl>
                    {sec.lines.map((l) => (
                      <div key={l.id} className={changed.has(`${sec.id}:${l.id}`) ? "changed" : ""}>
                        <dt>{l.label}</dt>
                        <dd className={l.unknown ? "hx-unknown" : ""}>{l.unknown ? "Unknown" : l.text.replace(/^onset /, "")}</dd>
                        <SourceButton chip={l.source_chip} onOpen={setSource} />
                      </div>
                    ))}
                  </dl>
                </section>
              ))}
            </div>

            <aside className="hx-col">
              <section className="hx-card hx-actions">
                <h3>Response</h3>
                {pendingAlert ? (
                  <button type="button" className="hx-primary" onClick={() => post("/api/hospital/ack", { alert_version: pendingAlert.version })}>
                    Acknowledge
                  </button>
                ) : (
                  <p className="hx-done">Pre-alert acknowledged</p>
                )}
                {bayReady ? (
                  <p className="hx-done">Bay ready</p>
                ) : (
                  <button type="button" className="hx-secondary" onClick={() => post("/api/hospital/bay", { status: "ready" })}>
                    Mark bay ready
                  </button>
                )}
                {!bayReady && view.bay_task?.title && <p className="hx-dim">{view.bay_task.title}</p>}
              </section>

              {source && (
                <section className="hx-card">
                  <h3>
                    Source from scene
                    <button type="button" className="hx-source" onClick={() => setSource(null)}>
                      Close
                    </button>
                  </h3>
                  <video
                    key={`${source.clip}-${source.timestamp}`}
                    controls
                    autoPlay
                    src={`/media/footage/${source.clip}#t=${source.timestamp || 0}`}
                  />
                </section>
              )}
              <p className="hx-note">Values captured en route. Confirm on arrival.</p>
            </aside>
          </div>
        </main>
      )}
    </div>
  );
}
