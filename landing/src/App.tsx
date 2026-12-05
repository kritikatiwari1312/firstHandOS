import { useEffect, useRef, useState, type FormEvent } from "react";
import { motion, useInView, useReducedMotion } from "framer-motion";
import "./App.css";

const LIVE = "https://firsthandos-326060179175.us-central1.run.app";

const STEPS = [
  {
    n: "01",
    title: "Capture",
    text: "Camera frames, the monitor, and crew speech, each stamped with its moment.",
  },
  {
    n: "02",
    title: "Draft",
    text: "A numbered, immutable snapshot of the report. It does not change after that.",
  },
  {
    n: "03",
    title: "Approve",
    text: "The crew says Confirm. Only the latest draft can be sent. Replaced drafts are refused.",
  },
  {
    n: "04",
    title: "Acknowledge",
    text: "The hospital accepts that exact version. A late yes on an old one leaves the newer pending.",
  },
  {
    n: "05",
    title: "Bay ready",
    text: "A separate nurse task. Accepting the report is not the same as the bay being ready.",
  },
] as const;

function useStepIndex(reduce: boolean | null) {
  const ref = useRef<HTMLElement>(null);
  const [active, setActive] = useState(0);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const nodes = [...el.querySelectorAll<HTMLElement>("[data-step]")];

    const pick = () => {
      const mark = window.innerHeight * 0.55;
      let best = 0;
      nodes.forEach((node, i) => {
        const r = node.getBoundingClientRect();
        if (r.top <= mark) best = i;
      });
      setActive((prev) => (prev === best ? prev : best));
    };

    pick();
    if (reduce) return;
    window.addEventListener("scroll", pick, { passive: true });
    window.addEventListener("resize", pick);
    return () => {
      window.removeEventListener("scroll", pick);
      window.removeEventListener("resize", pick);
    };
  }, [reduce]);

  return { ref, active };
}

export default function App() {
  const reduce = useReducedMotion();
  const [menu, setMenu] = useState(false);
  const [dialog, setDialog] = useState(false);
  const [sent, setSent] = useState(false);
  const { ref: archRef, active: archStep } = useStepIndex(reduce);
  const heroRef = useRef<HTMLElement>(null);
  const heroIn = useInView(heroRef, { once: true, amount: 0.3 });

  const openPilot = () => {
    setSent(false);
    setDialog(true);
    setMenu(false);
  };

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    setSent(true);
  };

  return (
    <div className="site">
      <header className="nav">
        <a className="wordmark" href="#top">
          FirstHand<span>OS</span>
        </a>
        <nav className="links" aria-label="Primary">
          <a href="#call">The call</a>
          <a href="#loop">The loop</a>
          <a href="#product">Product</a>
          <a href="#trust">Trust</a>
        </nav>
        <div className="nav-actions">
          <button className="text-btn" type="button" onClick={openPilot}>
            Request a pilot
          </button>
          <a className="btn btn-teal btn-nav" href={LIVE} target="_blank" rel="noreferrer">
            See the stroke case
          </a>
          <button
            className="burger"
            type="button"
            aria-label={menu ? "Close menu" : "Open menu"}
            aria-expanded={menu}
            onClick={() => setMenu((v) => !v)}
          >
            <i />
            <i />
            <i />
          </button>
        </div>
      </header>

      {menu && (
        <div className="drawer">
          <a href="#call" onClick={() => setMenu(false)}>
            The call
          </a>
          <a href="#loop" onClick={() => setMenu(false)}>
            The loop
          </a>
          <a href="#product" onClick={() => setMenu(false)}>
            Product
          </a>
          <a href="#trust" onClick={() => setMenu(false)}>
            Trust
          </a>
          <button type="button" onClick={openPilot}>
            Request a pilot
          </button>
          <a className="btn btn-teal" href={LIVE} target="_blank" rel="noreferrer">
            See the stroke case
          </a>
        </div>
      )}

      <main id="top">
        {/* SceneSafe hero: promise + live mapping composite */}
        <section className="hero" ref={heroRef}>
          <div className="wrap hero-grid">
            <motion.div
              className="hero-copy"
              initial={reduce ? false : { opacity: 0, y: 18 }}
              animate={heroIn || reduce ? { opacity: 1, y: 0 } : undefined}
              transition={{ duration: 0.55, ease: [0.22, 1, 0.36, 1] }}
            >
              <img className="hero-mark" src="/3d/shield.jpg" alt="" />
              <h1>Both hands on the patient. The ER already knows.</h1>
              <p className="lede">
                An ambulance body camera and the medic’s voice become one numbered hospital handover. Nothing is sent until a person says yes.
              </p>
              <div className="cta-row">
                <a className="btn btn-teal" href={LIVE} target="_blank" rel="noreferrer">
                  See the stroke case
                </a>
                <a className="btn btn-ghost" href="#call">
                  Follow one call
                </a>
              </div>
            </motion.div>

            <motion.div
              className="hero-stage"
              initial={reduce ? false : { opacity: 0, y: 24 }}
              animate={heroIn || reduce ? { opacity: 1, y: 0 } : undefined}
              transition={{ duration: 0.65, delay: 0.08, ease: [0.22, 1, 0.36, 1] }}
            >
              <div className="stage-shell">
                <div className="stage-bar">
                  <span className="rec">
                    <i /> REC 00:18
                  </span>
                  <span>Crew · pre-alert</span>
                  <span className="pill">Draft v3</span>
                </div>
                <div className="stage-split">
                  <div className="stage-left">
                    <p className="stage-kicker">Heard on scene</p>
                    <p className="quote">
                      “Hey FHOS, pre-alert Virginia Beach General.”
                      <sup>1</sup>
                    </p>
                    <p className="quote muted">
                      Stroke alert. Pressure 178 over 102. Sugar 117.
                      <sup>2</sup> When was she last seen well?
                    </p>
                    <p className="quote">
                      “One hour ago.”
                      <sup>3</sup>
                    </p>
                  </div>
                  <div className="stage-right">
                    <p className="stage-kicker">Filed to the handover</p>
                    <ul className="filed">
                      <li>
                        <span className="tag">1</span>
                        <div>
                          <strong>Destination</strong>
                          <em>Virginia Beach General</em>
                        </div>
                      </li>
                      <li>
                        <span className="tag">2</span>
                        <div>
                          <strong>Stroke alert</strong>
                          <em>BP 178/102 · Glucose 117</em>
                        </div>
                      </li>
                      <li>
                        <span className="tag">3</span>
                        <div>
                          <strong>Last seen well</strong>
                          <em>1 hour ago</em>
                        </div>
                      </li>
                    </ul>
                    <div className="stage-foot">
                      <span>Human confirm required</span>
                      <span className="ok">Waiting</span>
                    </div>
                  </div>
                </div>
              </div>
            </motion.div>
          </div>
        </section>

        {/* SceneSafe: same run, three rooms */}
        <section className="rooms" id="call">
          <div className="wrap">
            <h2>One stroke case. Three rooms. One version.</h2>
            <p className="sub">
              The crew speaks, command can reroute, the hospital accepts. Nothing is re-keyed between tools. The report is the same numbered draft everywhere.
            </p>
            <div className="room-grid">
              <article className="room">
                <header>
                  <span>Crew</span>
                  <em>/console</em>
                </header>
                <div className="room-ui">
                  <div className="chip live">Live record</div>
                  <p className="room-line">Hey FHOS · pre-alert VBG</p>
                  <div className="meter">
                    <span>Draft v3</span>
                    <span>Confirm to send</span>
                  </div>
                </div>
                <p>Voice pre-alert, ask the past, and a yes that only covers the latest draft.</p>
              </article>
              <article className="room">
                <header>
                  <span>Command</span>
                  <em>/dispatch</em>
                </header>
                <div className="room-ui">
                  <div className="chip warn">Diversion</div>
                  <p className="room-line">VBG full · suggest Sentara</p>
                  <div className="meter">
                    <span>Needs dispatch yes</span>
                    <span>Needs medic yes</span>
                  </div>
                </div>
                <p>Hospital status and a reroute that still needs the medic’s confirm.</p>
              </article>
              <article className="room">
                <header>
                  <span>Hospital</span>
                  <em>/hospital</em>
                </header>
                <div className="room-ui">
                  <div className="chip ok">Acknowledged</div>
                  <p className="room-line">Sam · accepted draft v3</p>
                  <div className="meter">
                    <span>Bay task open</span>
                    <span>Separate yes</span>
                  </div>
                </div>
                <p>Accept that exact version. The bay is still the nurse’s job.</p>
              </article>
            </div>
          </div>
        </section>

        {/* SceneSafe live call: transcript writes the draft */}
        <section className="live">
          <div className="wrap">
            <p className="when">14:08 · On scene</p>
            <h2>One stroke alert, charted while it happened.</h2>
            <p className="sub">Left side is the crew. Right side is the handover writing itself. No second telling in a hallway.</p>
            <div className="live-grid">
              <div className="panel truck">
                <div className="panel-bar">
                  <span className="rec">
                    <i /> REC
                  </span>
                  <span>Body cam · medic voice</span>
                </div>
                <ol className="transcript">
                  <li className="medic">
                    <span>Medic</span>Hey FHOS, pre-alert Virginia Beach General.
                  </li>
                  <li>
                    <span>FHOS</span>Stroke alert. Pressure 178 over 102. Sugar 117. When was she last seen well?
                  </li>
                  <li className="medic">
                    <span>Medic</span>One hour ago.
                  </li>
                  <li>
                    <span>FHOS</span>Added. Confirm to send?
                  </li>
                  <li className="medic">
                    <span>Medic</span>Confirm.
                  </li>
                  <li>
                    <span>FHOS</span>Sent. Sam has acknowledged.
                  </li>
                </ol>
              </div>
              <div className="panel draft">
                <div className="panel-bar">
                  <span>Handover · draft</span>
                  <span className="writing">Writing</span>
                </div>
                <dl className="report">
                  <div>
                    <dt>Alert</dt>
                    <dd>Stroke</dd>
                  </div>
                  <div>
                    <dt>Blood pressure</dt>
                    <dd>178 / 102</dd>
                  </div>
                  <div>
                    <dt>Glucose</dt>
                    <dd>117</dd>
                  </div>
                  <div>
                    <dt>Last seen well</dt>
                    <dd>1 hour ago</dd>
                  </div>
                  <div>
                    <dt>Destination</dt>
                    <dd>Virginia Beach General</dd>
                  </div>
                  <div>
                    <dt>Version</dt>
                    <dd>v3 · acknowledged</dd>
                  </div>
                </dl>
                <p className="trace">Each field stays tied to the moment it came from. Ask what the monitor showed earlier and the frame is there.</p>
              </div>
            </div>
          </div>
        </section>

        {/* Abridge-style three moments */}
        <section className="moments">
          <div className="wrap">
            <h2>Intelligence for the run, not another form.</h2>
            <p className="sub">Prep is not the point. The crew keeps both hands on the patient. The hospital receives the same moment.</p>
            <div className="moment-grid">
              <article>
                <p className="when">On scene</p>
                <h3>It sees and listens</h3>
                <p>The camera reads the monitor. Clinical facts come out of ordinary talk. Nobody has to recite the numbers aloud.</p>
              </article>
              <article>
                <p className="when">In transit</p>
                <h3>It asks and waits</h3>
                <p>If last-seen-well was never said, it asks. If it was not captured, the report says unknown. Nothing leaves until Confirm.</p>
              </article>
              <article>
                <p className="when">At the bay</p>
                <h3>It proves and adapts</h3>
                <p>Ask for the earlier frame. On diversion it names another hospital, says why, and still needs two yeses.</p>
              </article>
            </div>
          </div>
        </section>

        {/* Corefy animated architecture */}
        <section className="loop" id="loop" ref={archRef}>
          <div className="wrap">
            <h2>From speech to an acknowledged version.</h2>
            <p className="sub">
              A replaced draft is refused. A late acknowledgment of an old version leaves the newer one pending.
            </p>

            <div className="arch-layout">
              <div className="arch-sticky">
                <div className={`arch-diagram active-${archStep}`}>
                  <svg className="arch-wires" viewBox="0 0 1000 120" preserveAspectRatio="none" aria-hidden>
                    <path className="wire base" d="M100 60 H900" />
                    <path className="wire pulse" d="M100 60 H900" pathLength={100} />
                  </svg>
                  <div className="arch-progress" aria-hidden>
                    <i />
                  </div>
                  <div className="arch-nodes">
                    {STEPS.map((step, i) => (
                      <button
                        key={step.title}
                        type="button"
                        className={`node ${archStep === i ? "on" : ""} ${archStep > i ? "done" : ""}`}
                        onClick={() => {
                          const target = document.querySelector<HTMLElement>(`[data-step="${i}"]`);
                          if (!target) return;
                          const top = window.scrollY + target.getBoundingClientRect().top - window.innerHeight * 0.35;
                          window.scrollTo({ top, behavior: reduce ? "auto" : "smooth" });
                        }}
                      >
                        <span>{step.n}</span>
                        <strong>{step.title}</strong>
                      </button>
                    ))}
                  </div>
                  <p className="arch-caption">{STEPS[archStep].text}</p>
                </div>
              </div>

              <div className="arch-steps">
                {STEPS.map((step, i) => (
                  <article key={step.title} data-step={i} className={archStep === i ? "on" : ""}>
                    <span>{step.n}</span>
                    <div>
                      <h3>{step.title}</h3>
                      <p>{step.text}</p>
                    </div>
                  </article>
                ))}
              </div>
            </div>
          </div>
        </section>

        {/* Linear-style product showcases */}
        <section className="product" id="product">
          <div className="wrap">
            <h2>Built like a product, not a brochure.</h2>
            <p className="sub">Dense surfaces from the live prototype. Each one is a real room on the case.</p>
          </div>

          <div className="feature wrap">
            <div className="feature-copy">
              <p className="when">Crew</p>
              <h3>Speak the pre-alert. Confirm the draft.</h3>
              <p>
                Hey FHOS starts the case. The report fills as the call happens. Only the latest numbered draft can be sent. Ask what the monitor showed and the frame comes back.
              </p>
              <a className="text-link" href={`${LIVE}/console`} target="_blank" rel="noreferrer">
                Open the crew console
              </a>
            </div>
            <div className="feature-ui">
              <div className="ui-chrome">
                <div className="dots" aria-hidden>
                  <i />
                  <i />
                  <i />
                </div>
                <span>firsthandos · crew</span>
              </div>
              <div className="ui-body">
                <aside>
                  <button type="button" className="on">
                    Live
                  </button>
                  <button type="button">Report</button>
                  <button type="button">Ask past</button>
                  <button type="button">Voice</button>
                </aside>
                <div className="ui-main">
                  <div className="ui-card">
                    <header>
                      <strong>Draft v3</strong>
                      <span>Immutable</span>
                    </header>
                    <ul>
                      <li>
                        Stroke alert <em>from monitor</em>
                      </li>
                      <li>
                        178 / 102 <em>camera</em>
                      </li>
                      <li>
                        Glucose 117 <em>camera</em>
                      </li>
                      <li>
                        Last seen well · 1h <em>speech</em>
                      </li>
                    </ul>
                    <button type="button" className="ui-cta">
                      Confirm to send
                    </button>
                  </div>
                  <div className="ui-side">
                    <p className="ui-label">Ask the past</p>
                    <p className="ui-q">What did the monitor show earlier?</p>
                    <div className="frame-box">Frame · 00:12 · SpO₂ strip</div>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div className="feature wrap flip">
            <div className="feature-copy">
              <p className="when">Hospital</p>
              <h3>Accept that version. Then ready the bay.</h3>
              <p>
                Sam acknowledges draft v3. Accepting the report is not bay ready. A late yes on an older draft leaves the newer one still waiting.
              </p>
              <a className="text-link" href={`${LIVE}/hospital`} target="_blank" rel="noreferrer">
                Open the hospital view
              </a>
            </div>
            <div className="feature-ui">
              <div className="ui-chrome">
                <div className="dots" aria-hidden>
                  <i />
                  <i />
                  <i />
                </div>
                <span>firsthandos · hospital</span>
              </div>
              <div className="ui-body hospital">
                <div className="ui-card wide">
                  <header>
                    <strong>Pre-alert · Virginia Beach General</strong>
                    <span className="ok">v3</span>
                  </header>
                  <div className="vitals-row">
                    <div>
                      <em>Alert</em>
                      <strong>Stroke</strong>
                    </div>
                    <div>
                      <em>BP</em>
                      <strong>178/102</strong>
                    </div>
                    <div>
                      <em>Glucose</em>
                      <strong>117</strong>
                    </div>
                    <div>
                      <em>LSW</em>
                      <strong>1 hour</strong>
                    </div>
                  </div>
                  <div className="ack-row">
                    <button type="button" className="ui-cta">
                      Acknowledge v3
                    </button>
                    <button type="button" className="ui-ghost">
                      Mark bay ready
                    </button>
                  </div>
                  <p className="ui-note">Sam has acknowledged. Bay task still open.</p>
                </div>
              </div>
            </div>
          </div>

          <div className="feature wrap">
            <div className="feature-copy">
              <p className="when">Command</p>
              <h3>Suggest another hospital. Still need two yeses.</h3>
              <p>
                On diversion FirstHandOS names another destination and says why. Dispatch agrees, the medic agrees, then it re-alerts. One yes is never enough.
              </p>
              <a className="text-link" href={`${LIVE}/dispatch`} target="_blank" rel="noreferrer">
                Open dispatch
              </a>
            </div>
            <div className="feature-ui">
              <div className="ui-chrome">
                <div className="dots" aria-hidden>
                  <i />
                  <i />
                  <i />
                </div>
                <span>firsthandos · command</span>
              </div>
              <div className="ui-body">
                <div className="ui-card wide">
                  <header>
                    <strong>Reroute proposal</strong>
                    <span className="warn">Diversion</span>
                  </header>
                  <p className="ui-q">Virginia Beach General is full. Suggest Sentara Princess Anne · closer bay for stroke.</p>
                  <div className="ack-row">
                    <button type="button" className="ui-cta">
                      Dispatch yes
                    </button>
                    <button type="button" className="ui-ghost">
                      Waiting on medic
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Trust */}
        <section className="trust" id="trust">
          <div className="wrap">
            <h2>What has to be true before a hospital should trust it.</h2>
            <div className="law">
              <h3>Unknown stays unknown.</h3>
              <p>If the camera and the crew never caught it, that is what the report says.</p>
            </div>
            <div className="law">
              <h3>Only the latest draft can be sent.</h3>
              <p>The crew says Confirm. A replaced draft is refused. The hospital accepts that exact version.</p>
            </div>
            <div className="law">
              <h3>Ask what the monitor showed.</h3>
              <p>It returns the frame from that moment, not only a summary.</p>
            </div>
            <div className="law">
              <h3>A full hospital needs two yeses.</h3>
              <p>It names another and says why. Dispatch agrees, the medic agrees, then it re-alerts.</p>
            </div>
          </div>
        </section>

        <section className="closing">
          <div className="wrap close-card">
            <h2>Don’t trust the page. Run the case.</h2>
            <p>
              A recorded stroke handover, no account. Or bring a clip of your own. It stays a draft and is never sent. Desktop Chrome or Edge.
            </p>
            <div className="cta-row">
              <a className="btn btn-teal" href={LIVE} target="_blank" rel="noreferrer">
                See the stroke case
              </a>
              <a className="btn btn-ghost" href={`${LIVE}/own`} target="_blank" rel="noreferrer">
                Bring your own clip
              </a>
              <button className="btn btn-ghost" type="button" onClick={openPilot}>
                Request a pilot
              </button>
            </div>
          </div>
        </section>
      </main>

      <footer className="foot">
        <div className="wrap foot-row">
          <strong className="wordmark">
            FirstHand<span>OS</span>
          </strong>
          <span>A prototype. Do not upload real patient footage.</span>
        </div>
      </footer>

      {dialog && (
        <div className="modal-back" onClick={() => setDialog(false)}>
          <div className="modal" role="dialog" aria-modal="true" aria-labelledby="dialog-title" onClick={(e) => e.stopPropagation()}>
            <button className="modal-x" type="button" aria-label="Close" onClick={() => setDialog(false)}>
              ×
            </button>
            <h2 id="dialog-title">Request a pilot</h2>
            {sent ? (
              <p className="sent">Request received. We will follow up at the address you entered.</p>
            ) : (
              <form onSubmit={onSubmit}>
                <label>
                  Work email
                  <input type="email" name="email" required placeholder="you@hospital.org" autoComplete="email" />
                </label>
                <label>
                  I am
                  <select name="role" defaultValue="crew">
                    <option value="crew">On an emergency crew</option>
                    <option value="hospital">At the receiving hospital</option>
                    <option value="dispatch">In dispatch</option>
                  </select>
                </label>
                <button className="btn btn-teal btn-block" type="submit">
                  Request a pilot
                </button>
              </form>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
