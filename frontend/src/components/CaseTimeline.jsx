import "./timeline.css";

const clock = (iso) => new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false });
const span = (from, to) => {
  const s = Math.max(0, Math.round((Date.parse(to) - Date.parse(from)) / 1000));
  return s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${s % 60} s`;
};

/** The case so far, from its own recorded timestamps. Steps that needed a person name them. */
export default function CaseTimeline({ data, reroute, facilities }) {
  const alerts = data?.alerts || [];
  const started = data?.unit?.activated_at;
  if (!started && !alerts.length) return null;

  const first = alerts[0];
  const report = (data?.versions || [])[0];
  const accepted = alerts.find((a) => a.acknowledged_at);
  const diverted = (data?.activity || []).find((a) => / is on diversion$/.test(a.text));
  const next = first && alerts.find((a) => a.facility_id !== first.facility_id);
  const short = (id) => facilities.find((f) => f.id === id)?.short || "Hospital";
  const by = (name) => (name ? `by ${name}` : "");

  const steps = [
    { label: "Unit active", at: started, note: "MED-7" },
    { label: "Report ready", at: report?.created_at, note: report ? `Version ${report.version}` : "" },
    { label: "Pre-alert sent", at: first?.sent_at, note: by((data?.versions || []).find((v) => v.version === first?.version)?.approved_by) },
    { label: "Accepted", at: accepted?.acknowledged_at, note: by(accepted?.acknowledged_by) },
  ];
  // The diversion half only appears once a diversion happens.
  if (diverted) {
    const held = reroute?.status === "declined";
    steps.push(
      { label: "Diversion", at: diverted.at, note: diverted.text.replace(" is on diversion", ""), warn: true },
      { label: "Reroute approved", at: reroute?.approved_at, note: by(reroute?.approved_by) },
      { label: held ? "Medic held" : "Medic confirmed", at: reroute?.answered_at, note: by(reroute?.answered_by), warn: held },
      { label: "New hospital alerted", at: next?.sent_at, note: next ? short(next.facility_id) : "" },
    );
  }
  const waiting = steps.findIndex((s) => !s.at);

  return (
    <div className="tl" aria-label="Case timeline">
      <ol>
        {steps.map((s, i) => (
          <li key={s.label} className={`${s.at ? "done" : i === waiting ? "next" : ""} ${s.warn && s.at ? "warn" : ""}`}>
            <i />
            <strong>{s.label}</strong>
            <span>{s.at ? clock(s.at) : "—"}</span>
            <small>{s.at ? s.note : ""}</small>
          </li>
        ))}
      </ol>
      {first && accepted && (
        <p>
          <b>{span(first.sent_at, accepted.acknowledged_at)}</b>
          pre-alert to acceptance
        </p>
      )}
    </div>
  );
}
