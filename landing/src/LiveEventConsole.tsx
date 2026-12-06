type TimelineKind = "spoken" | "camera" | "fact" | "vitals" | "ask" | "confirm" | "ack";

type TimelineEvent = {
  id: string;
  at: number;
  time: string;
  kind: TimelineKind;
  label: string;
  text?: string;
  vitals?: { key: string; value: string; unit: string; tone?: "alert" | "plain" }[];
};

/** Live record from the prototype: crew talk and what the camera or monitor captured. */
const TIMELINE: TimelineEvent[] = [
  {
    id: "c1",
    at: 0.04,
    time: "14:07",
    kind: "camera",
    label: "Camera",
    text: "Patient on the sidewalk. A responder approaches.",
  },
  {
    id: "s1",
    at: 0.1,
    time: "14:07",
    kind: "spoken",
    label: "Crew",
    text: "Ma’am, I’m with the ambulance. Can you hear me?",
  },
  {
    id: "s2",
    at: 0.16,
    time: "14:08",
    kind: "spoken",
    label: "Crew",
    text: "We’ll do everything at once and take good care of you.",
  },
  {
    id: "c2",
    at: 0.22,
    time: "14:08",
    kind: "camera",
    label: "Camera",
    text: "Patient on the stretcher, inside the ambulance.",
  },
  {
    id: "c3",
    at: 0.28,
    time: "14:09",
    kind: "camera",
    label: "Camera",
    text: "Monitor placed on the patient.",
  },
  {
    id: "f1",
    at: 0.34,
    time: "14:09",
    kind: "fact",
    label: "Filed",
    text: "Glucose 117 · sugar normal",
  },
  {
    id: "f2",
    at: 0.4,
    time: "14:10",
    kind: "fact",
    label: "Filed",
    text: "BFAST done. RACE done.",
  },
  {
    id: "s3",
    at: 0.46,
    time: "14:11",
    kind: "spoken",
    label: "Crew",
    text: "Virginia Beach General, the Stroke Center.",
  },
  {
    id: "f3",
    at: 0.52,
    time: "14:12",
    kind: "fact",
    label: "Filed",
    text: "12-lead en route · lights and sirens",
  },
  {
    id: "c4",
    at: 0.58,
    time: "14:13",
    kind: "camera",
    label: "Camera",
    text: "Blood pressure cuff on the arm.",
  },
  {
    id: "v1",
    at: 0.64,
    time: "14:14",
    kind: "vitals",
    label: "Monitor",
    vitals: [
      { key: "HR", value: "88", unit: "bpm" },
      { key: "BP", value: "178/102", unit: "mmHg", tone: "alert" },
      { key: "SpO₂", value: "96", unit: "%" },
    ],
  },
  {
    id: "s4",
    at: 0.7,
    time: "14:15",
    kind: "spoken",
    label: "Crew",
    text: "Pre-alert Virginia Beach General.",
  },
  {
    id: "a1",
    at: 0.76,
    time: "14:15",
    kind: "ask",
    label: "FHOS",
    text: "Stroke alert. When was she last seen well?",
  },
  {
    id: "f4",
    at: 0.82,
    time: "14:16",
    kind: "fact",
    label: "Filed",
    text: "Last seen well · 1 hour ago",
  },
  {
    id: "a2",
    at: 0.87,
    time: "14:16",
    kind: "ask",
    label: "FHOS",
    text: "Added. Confirm to send?",
  },
  {
    id: "k1",
    at: 0.92,
    time: "14:17",
    kind: "confirm",
    label: "Crew",
    text: "Confirm. Draft v1 sent.",
  },
  {
    id: "k2",
    at: 0.97,
    time: "14:18",
    kind: "ack",
    label: "Hospital",
    text: "Sam Okonkwo accepted draft v1.",
  },
];

function WaveIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden>
      <path d="M3 14c1.2-3 2.2-3 3.2 0s2 3 3.2 0 2-3 3.2 0 2 3 3.2 0 2-3 3.2 0" />
    </svg>
  );
}

function HeartIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden>
      <path d="M12 19s-6.2-3.8-6.2-8.1A3.5 3.5 0 0 1 12 8a3.5 3.5 0 0 1 6.2 2.9C18.2 15.2 12 19 12 19z" />
    </svg>
  );
}

function DocIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden>
      <path d="M7 3.5h7.2L19 8.2V20a1.5 1.5 0 0 1-1.5 1.5h-10A1.5 1.5 0 0 1 6 20V5A1.5 1.5 0 0 1 7.5 3.5H7z" />
      <path d="M14 3.8V8.2H18.4M9 12.5h6M9 16h4.2" />
    </svg>
  );
}

function CamIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden>
      <rect x="3" y="7" width="11" height="10" rx="2" />
      <path d="M14 10.2 19.2 7.8a.6.6 0 0 1 .9.55v7.3a.6.6 0 0 1-.9.55L14 13.8" />
    </svg>
  );
}

function GaugeIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden>
      <path d="M6.2 16.2a6 6 0 1 1 11.6 0" />
      <path d="M12 16.2 15.4 10.8" />
    </svg>
  );
}

function LungsIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden>
      <path d="M12 3.6v5" />
      <ellipse cx="8.1" cy="14.2" rx="3.15" ry="5" />
      <ellipse cx="15.9" cy="14.2" rx="3.15" ry="5" />
    </svg>
  );
}

function FactIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden>
      <path d="M7 7.5h10M7 12h10M7 16.5h6" />
    </svg>
  );
}

function CheckIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden>
      <path d="M5 12.5 9.2 17 19 7" />
    </svg>
  );
}

function KindIcon({ kind }: { kind: TimelineKind }) {
  if (kind === "spoken") return <span className="ss-kind">{<WaveIcon />}</span>;
  if (kind === "camera") return <span className="ss-kind">{<CamIcon />}</span>;
  if (kind === "fact") return <span className="ss-kind">{<FactIcon />}</span>;
  if (kind === "vitals") return <span className="ss-kind ss-kind-alert">{<HeartIcon />}</span>;
  if (kind === "ask") return <span className="ss-kind ss-kind-ask">?</span>;
  return <span className="ss-kind">{<CheckIcon />}</span>;
}

type Props = {
  progress: number;
  playing: boolean;
  recordHref: string;
};

export default function LiveEventConsole({ progress, playing, recordHref }: Props) {
  const done = progress >= 0.995;
  const events = TIMELINE.filter((e) => progress >= e.at);
  const vitalsOn = progress >= 0.64;

  return (
    <div className="ss-card" aria-live="polite">
      <div className="ss-hero">
        <h3 className="ss-title">
          One stroke case,
          <br />
          charted while it <em>happened.</em>
        </h3>
        <div className="ss-flow" aria-label="From scene to record">
          <div className="ss-flow-step">
            <span className="ss-flow-mark">
              <CamIcon />
            </span>
            Scene
          </div>
          <span className="ss-flow-link" aria-hidden />
          <div className="ss-flow-step">
            <span className="ss-flow-mark">
              <WaveIcon />
            </span>
            Voice
          </div>
          <span className="ss-flow-link" aria-hidden />
          <div className="ss-flow-step">
            <span className="ss-flow-mark">
              <DocIcon />
            </span>
            Patient Record
          </div>
        </div>
      </div>

      <div className="ss-window">
        <section className="ss-pane" aria-label="Live event timeline">
          <header className="ss-pane-head">
            <h4>Live event timeline</h4>
            <span className={`ss-live ${done && !playing ? "is-off" : ""}`}>
              <i /> Live
            </span>
          </header>
          <div className="ss-timeline-window">
            {events.length === 0 ? (
              <p className="ss-empty">Listening for the crew…</p>
            ) : (
              <ol
                className="ss-timeline"
                style={{ ["--ss-shift" as string]: Math.max(0, events.length - 4) }}
              >
                {events.map((ev, idx) => (
                  <li key={ev.id} className={`ss-item ss-item-${ev.kind}`}>
                    <div className="ss-rail" aria-hidden>
                      <span className="ss-dot" />
                      {idx < events.length - 1 ? <span className="ss-line" /> : null}
                    </div>
                  <article className="ss-event">
                    <div className="ss-event-top">
                      <time>{ev.time}</time>
                      <KindIcon kind={ev.kind} />
                      <strong>{ev.label}</strong>
                    </div>
                    {ev.text ? <p>{ev.text}</p> : null}
                    {ev.vitals ? (
                      <div className="ss-chips">
                        {ev.vitals.map((v) => (
                          <span key={v.key} data-tone={v.tone ?? "plain"}>
                            {v.key} {v.value} {v.unit}
                          </span>
                        ))}
                      </div>
                    ) : null}
                  </article>
                </li>
              ))}
            </ol>
            )}
          </div>
        </section>

        <section className="ss-pane ss-record" aria-label="Patient care record">
          <header className="ss-pane-head">
            <h4>
              Patient care record <span>· Draft</span>
            </h4>
            <span className={done ? "ss-saving is-saved" : "ss-saving"}>
              <i /> {done ? "Draft saved" : "Auto-saving"}
            </span>
          </header>

          <div className="ss-vitals">
            <div className={vitalsOn ? "is-on" : ""}>
              <HeartIcon />
              <em>HR</em>
              <strong>{vitalsOn ? "88" : "—"}</strong>
              <small>bpm</small>
            </div>
            <div className={vitalsOn ? "is-on is-alert" : ""}>
              <GaugeIcon />
              <em>BP</em>
              <strong>{vitalsOn ? "178/102" : "—"}</strong>
              <small>mmHg</small>
            </div>
            <div className={vitalsOn ? "is-on" : ""}>
              <LungsIcon />
              <em>SpO₂</em>
              <strong>{vitalsOn ? "96" : "—"}</strong>
              <small>%</small>
            </div>
          </div>

          <a className="ss-open" href={recordHref} target="_blank" rel="noreferrer">
            Open patient record →
          </a>
        </section>
      </div>
    </div>
  );
}
