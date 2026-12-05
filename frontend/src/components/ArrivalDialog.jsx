import { useEffect, useState } from "react";
import { api } from "../api";
import AmbulanceTracker from "./AmbulanceTracker.jsx";
import "./arrival.css";

// Which receiving nurse answers for each hospital.
const DESKS = { vbgh: "priya", "princess-anne": "lakshmi", leigh: "kavya", chesapeake: "farhan" };
const VITALS = { HR: "HR", SpO2: "SpO₂", NIBP: "BP", RR: "RR", TEMP: "Temp" };

/** The receiving hospital's patient card for a sent pre-alert, then the ambulance on its way once accepted. */
export default function ArrivalDialog({ alert, facility, version }) {
  const [view, setView] = useState(null);
  const [closed, setClosed] = useState(null);
  const [error, setError] = useState("");
  const [show, setShow] = useState(false);
  const user = DESKS[alert?.facility_id];
  const open = alert && ["sent", "unanswered", "acknowledged"].includes(alert.status);

  useEffect(() => {
    setShow(false);
    setError("");
    if (!open || !user) return undefined;
    api("/api/hospital", { user }).then(setView).catch((e) => setError(e.message));
    const id = setTimeout(() => setShow(true), 1500); // let "Sent." be heard first
    return () => clearTimeout(id);
  }, [alert?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!open || !show || !facility || closed === alert.id) return null;
  const accepted = alert.status === "acknowledged";
  const lines = (view?.sheet?.sections || []).flatMap((s) => s.lines || []);
  const vitals = lines.filter((l) => VITALS[l.id] && !l.unknown);
  const facts = lines.filter((l) => !VITALS[l.id] && !l.unknown && !["identity", "destination", "eta"].includes(l.id)).slice(0, 5);

  const accept = () =>
    api("/api/hospital/ack", { method: "POST", body: { alert_version: alert.version }, user }).catch((e) => setError(e.message));

  return (
    <div className="ad-back">
      <div className={`ad ${accepted ? "wide" : ""}`} role="dialog" aria-modal="true" aria-label={`${facility.name} pre-arrival`}>
        <header className={accepted ? "ok" : ""}>
          <div>
            <p>{facility.name} · Emergency department</p>
            <h2>{accepted ? `Accepted by ${alert.acknowledged_by || "the receiving nurse"}` : "Incoming patient. Acknowledgment needed"}</h2>
          </div>
          <span className="ad-eta"><b>{alert.eta_minutes}</b>min ETA</span>
        </header>

        {accepted ? (
          <AmbulanceTracker facility={facility} since={alert.acknowledged_at} eta={alert.eta_minutes} />
        ) : (
          <div className="ad-body">
            <h3>{view?.patient_label || "Patient"}</h3>
            {vitals.length > 0 && (
              <ul className="ad-vitals">
                {vitals.map((l) => (
                  <li key={l.id}><span>{VITALS[l.id]}</span><b>{String(l.text).replace(/^(HR|SpO2|NIBP|RR|TEMP)\s+/i, "")}</b></li>
                ))}
              </ul>
            )}
            <dl>
              {facts.map((l) => (
                <div key={l.id}><dt>{l.label}</dt><dd>{String(l.text).replace(/^onset\s+/i, "")}</dd></div>
              ))}
            </dl>
            <small>Report v{version} · approved by the crew</small>
          </div>
        )}

        {error && <p className="ad-error">{error}</p>}
        <footer>
          <button type="button" onClick={() => setClosed(alert.id)}>{accepted ? "Close" : "Later"}</button>
          {accepted ? (
            <a href="/hospital" target="_blank" rel="noreferrer">Open receiving board</a>
          ) : (
            <button type="button" className="go" onClick={accept}>Accept patient</button>
          )}
        </footer>
      </div>
    </div>
  );
}
