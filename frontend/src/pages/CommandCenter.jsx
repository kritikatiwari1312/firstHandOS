import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Ambulance, Bell, Hospital as HospitalIcon, LayoutGrid, Radio, Send, Video, X } from "lucide-react";
import * as maplibregl from "maplibre-gl";
import maplibreWorker from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import "maplibre-gl/dist/maplibre-gl.css";
import { api, setUser } from "../api";
import "./command.css";
import CaseTimeline from "../components/CaseTimeline.jsx";

maplibregl.setWorkerUrl(maplibreWorker);

const USER = "meera";
const IDLE_UNITS = ["MED-3", "MED-11", "MED-14"];

const LIGHT_STYLE = {
  version: 8,
  sources: {
    base: {
      type: "raster",
      tiles: [
        "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
      ],
      tileSize: 256,
      attribution: "Tiles © Esri · OSM",
    },
    labels: {
      type: "raster",
      tiles: [
        "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}",
      ],
      tileSize: 256,
    },
  },
  layers: [
    { id: "base", type: "raster", source: "base" },
    { id: "labels", type: "raster", source: "labels" },
  ],
};

function clock(iso) {
  if (!iso) return "";
  try {
    return new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false });
  } catch {
    return "";
  }
}

function isUnitAwake(state) {
  return ["activated", "capturing", "handover"].includes(state);
}

function markerEl(label, color) {
  const el = document.createElement("div");
  el.className = label === "MED-7" ? "cc-map-pin scene" : "cc-map-pin";
  el.innerHTML = `<i style="background:${color};color:${color}"></i><span>${label}</span>`;
  return el;
}

export default function CommandCenter({ demo = true, onSignOut }) {
  const mapRef = useRef(null);
  const mapObj = useRef(null);
  const [mapReady, setMapReady] = useState(false);
  const markersRef = useRef([]);
  const [scenario, setScenario] = useState(null);
  const [caseData, setCaseData] = useState(null);
  const [board, setBoard] = useState({ facilities: [], reroute: null, messages: [] });
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [now, setNow] = useState(() => new Date());
  const threadEnd = useRef(null);
  const [tab, setTab] = useState("channel");
  const [incoming, setIncoming] = useState(false);
  const [dismissed, setDismissed] = useState(false);
  const navigate = useNavigate();

  const load = useCallback(async () => {
    try {
      const [s, c, cmd] = await Promise.all([
        api("/api/scenario", { user: USER }),
        api("/api/case", { user: USER }),
        api("/api/command", { user: USER }),
      ]);
      setScenario(s);
      setCaseData(c);
      setBoard(cmd);
      setError(null);
    } catch (e) {
      setError(e.message);
    }
  }, []);

  useEffect(() => {
    setUser(USER);
    load();
    const es = new EventSource("/api/events");
    es.onmessage = () => load();
    const tick = setInterval(() => setNow(new Date()), 1000);
    return () => {
      es.close();
      clearInterval(tick);
    };
  }, [load]);

  useEffect(() => {
    const box = threadEnd.current?.parentElement;
    if (box) box.scrollTop = box.scrollHeight;
  }, [board.messages?.length, tab]);

  // The unit's feed arrives shortly after the desk opens; nothing plays until someone opens it.
  useEffect(() => {
    if (!demo) return undefined; // only the test account plays the recorded incoming unit
    const id = setTimeout(() => setIncoming(true), 2500);
    return () => clearTimeout(id);
  }, [demo]);

  const facilities = board.facilities?.length ? board.facilities : scenario?.facilities || [];
  const dest = caseData?.destination;
  const destId = dest?.facility_id;
  const loc = scenario?.location || { lon: -75.978, lat: 36.8512 };
  const awake = isUnitAwake(caseData?.unit?.state);
  const mapSig = useMemo(
    () =>
      JSON.stringify({
        destId,
        rerouting: !!board.reroute,
        lon: loc.lon,
        lat: loc.lat,
        facilities: facilities.map((f) => ({
          id: f.id,
          diversion: !!f.simulated_status?.diversion,
          eta: f.route?.eta_minutes,
        })),
      }),
    [facilities, destId, loc.lon, loc.lat, !!board.reroute],
  );

  // Refit when a card appears over the bottom of the map.
  useEffect(() => {
    mapObj.current?.fitAll?.();
  }, [awake, !!board.reroute]); // eslint-disable-line react-hooks/exhaustive-deps

  // Init map once scenario is ready
  useEffect(() => {
    if (!mapRef.current || mapObj.current || !scenario) return undefined;
    const map = new maplibregl.Map({
      container: mapRef.current,
      style: LIGHT_STYLE,
      center: [loc.lon, loc.lat],
      zoom: 11,
      attributionControl: true,
    });
    mapObj.current = map;
    map.on("load", () => {
      map.resize();
      setMapReady(true);
    });
    const watch = new ResizeObserver(() => {
      map.resize();
      if (map.fitAll) map.fitAll(); // keep every hospital in view at any window size
    });
    watch.observe(mapRef.current);
    return () => {
      watch.disconnect();
      markersRef.current.forEach((m) => m.remove());
      markersRef.current = [];
      map.remove();
      mapObj.current = null;
      setMapReady(false);
    };
    // The map is made once; later data only repaints markers and the route.
  }, [!!scenario]); // eslint-disable-line react-hooks/exhaustive-deps

  // The dashes run from the unit toward the destination.
  useEffect(() => {
    if (!mapReady || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return undefined;
    const frames = [[0, 4, 3], [1, 4, 2], [2, 4, 1], [3, 4, 0], [0, 1, 3, 3], [0, 2, 3, 2], [0, 3, 3, 1]];
    let step = 0;
    const id = setInterval(() => {
      const map = mapObj.current;
      step = (step + 1) % frames.length;
      if (map?.getLayer("cc-dest-route-flow")) map.setPaintProperty("cc-dest-route-flow", "line-dasharray", frames[step]);
    }, 90);
    return () => clearInterval(id);
  }, [mapReady]);

  // Update markers + destination route when data changes
  useEffect(() => {
    const map = mapObj.current;
    if (!map || !scenario || !mapReady) return;

    const paint = () => {
      markersRef.current.forEach((m) => m.remove());
      markersRef.current = [];

      const bounds = new maplibregl.LngLatBounds();
      bounds.extend([loc.lon, loc.lat]);

      const scene = new maplibregl.Marker({ element: markerEl("MED-7", "#0b7d6b") })
        .setLngLat([loc.lon, loc.lat])
        .addTo(map);
      markersRef.current.push(scene);

      facilities.forEach((f) => {
        if (f.lon == null || f.lat == null) return;
        bounds.extend([f.lon, f.lat]);
        const diverted = !!f.simulated_status?.diversion;
        const isDest = destId === f.id;
        const color = diverted ? "#c93a2e" : isDest ? "#5b3fd6" : "#948a7c";
        const m = new maplibregl.Marker({ element: markerEl(f.short || f.id, color) })
          .setLngLat([f.lon, f.lat])
          .setPopup(
            new maplibregl.Popup({ offset: 16 }).setHTML(
              `<strong>${f.name || f.short}</strong><br/>ETA ~${f.route?.eta_minutes ?? "?"} min<br/>ED beds ${
                f.simulated_status?.ed_beds ?? "—"
              }`,
            ),
          )
          .addTo(map);
        markersRef.current.push(m);
      });

      const routeId = "cc-dest-route";
      for (const id of [`${routeId}-flow`, `${routeId}-glow`]) if (map.getLayer(id)) map.removeLayer(id);
      if (map.getLayer(routeId)) map.removeLayer(routeId);
      if (map.getSource(routeId)) map.removeSource(routeId);

      const destFacility = facilities.find((f) => f.id === destId);
      const geom = destFacility?.route?.geometry;
      if (geom && Array.isArray(geom) && geom.length >= 2) {
        map.addSource(routeId, {
          type: "geojson",
          data: { type: "Feature", geometry: { type: "LineString", coordinates: geom } },
        });
        map.addLayer({
          id: routeId,
          type: "line",
          source: routeId,
          paint: { "line-color": "#5b3fd6", "line-width": 5 },
        });
        map.addLayer({ id: `${routeId}-glow`, type: "line", source: routeId, paint: { "line-color": "#5b3fd6", "line-width": 18, "line-blur": 14, "line-opacity": 0.7 } }, routeId);
        map.addLayer({ id: `${routeId}-flow`, type: "line", source: routeId, paint: { "line-color": "#ffffff", "line-width": 2, "line-dasharray": [0, 4, 3] } });
        geom.forEach((c) => bounds.extend(c));
      }

      map.fitAll = () => {
        const box = map.getContainer();
        const side = Math.min(70, box.clientWidth / 8);
        const covered = ["tl", "cc-reroute"].map((n) => box.parentElement.querySelector(`.${n}`)).filter(Boolean);
        const cards = covered.length ? Math.max(...covered.map((el) => box.parentElement.clientHeight - el.offsetTop)) + 24 : 60;
        const bottom = Math.min(cards, box.clientHeight * 0.55); // keep pins above the cards
        map.fitBounds(bounds, { padding: { top: 70, left: side, right: side, bottom }, maxZoom: 12, duration: 0 });
      };
      map.resize();
      map.fitAll();
    };

    paint();
  }, [mapReady, mapSig]); // eslint-disable-line react-hooks/exhaustive-deps

  async function act(action, body = {}) {
    setBusy(true);
    try {
      const next = await api(`/api/command/${action}`, { method: "POST", body, user: USER });
      setBoard(next);
      setCaseData(await api("/api/case", { user: USER }));
      setError(null);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleFollowup(id) {
    setBusy(true);
    try {
      await api(`/api/dispatch/followup/${id}`, {
        method: "POST",
        body: { note: "Calling receiving bay" },
        user: USER,
      });
      await load();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function sendMessage(e) {
    e.preventDefault();
    const text = draft.trim();
    if (!text) return;
    setDraft("");
    await act("message", { text });
  }

  const reroute = board.reroute;
  const messages = board.messages || [];
  const openFollowups = (caseData?.followups || []).filter((f) => f.status === "open");
  const activity = [...(caseData?.activity || [])]
    .filter((a) => (a.kind === "system" || a.kind === "unit") && !a.text.startsWith("Unit →"))
    .map((a) => ({ ...a, text: a.text.startsWith("Body unit activated") ? "MED-7 started recording" : a.text }))
    .reverse();
  const reasonLabel = reroute?.reason_source === "gemini" ? "Suggested by Gemini" : "Suggested by routing rules";
  const alert = (caseData?.alerts || []).at(-1);
  const diversions = facilities.filter((f) => f.simulated_status?.diversion).length;
  const openAlerts = (caseData?.alerts || []).filter((a) => a.status === "sent" || a.status === "unanswered").length;
  const eta = alert?.status !== "cancelled" ? alert?.eta_minutes : null;
  const waitingFeed = incoming && !awake;
  const openFeed = () => navigate(awake || alert || messages.length ? "/console" : "/console?live=1");
  const time = now.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false });

  return (
    <div className="cc">
      <nav className="cc-rail" aria-label="Workspaces">
        <img className="cc-logo" src="/mark.png" alt="FHOS" />
        <Link to="/" className="on" title="Command center"><LayoutGrid size={20} /><span>Command</span></Link>
        <Link to="/console" title="Unit console"><Video size={20} /><span>Unit</span></Link>
        <Link to="/hospital" title="Receiving desk"><HospitalIcon size={20} /><span>Receiving</span></Link>
        {onSignOut && (
          <button type="button" className="cc-signout" onClick={onSignOut}>Sign out</button>
        )}
      </nav>

      <header className="cc-top">
        <div>
          <h1>Command center</h1>
          <p>FirstHandOS · Virginia Beach EMS</p>
        </div>
        <dl className="cc-stats">
          <div><dt>Units on call</dt><dd>{awake ? 1 : 0}<small>/4</small></dd></div>
          <div><dt>Awaiting acknowledgment</dt><dd>{openAlerts}</dd></div>
          <div className={diversions ? "warn" : ""}><dt>On diversion</dt><dd>{diversions}<small>/{facilities.length}</small></dd></div>
        </dl>
        <div className="cc-top-right">
          <button type="button" className="cc-bell" aria-label="Show activity" onClick={() => setTab("activity")}>
            <Bell size={18} />
            {(openFollowups.length > 0 || waitingFeed) && <i />}
          </button>
          <time className="cc-clock">{time}</time>
        </div>
      </header>

      <aside className="cc-units" aria-label="Units">
        <h2>Units</h2>
        <article className={`cc-unit ${awake ? "active" : ""} ${waitingFeed ? "ringing" : ""}`}>
          <header>
            <span className="cc-unit-icon"><Ambulance size={18} /></span>
            <strong>MED-7</strong>
            <span className={`cc-pill ${awake || waitingFeed ? "live" : ""}`}>
              {awake ? "On call" : waitingFeed ? "Incoming" : "Standby"}
            </span>
          </header>
          {awake && (
            <>
              <p className="cc-patient">{caseData?.patient_label}</p>
              <dl>
                <div><dt>Destination</dt><dd>{dest?.short || "Not chosen"}</dd></div>
                <div><dt>ETA</dt><dd>{eta != null ? `${eta} min` : "—"}</dd></div>
                <div><dt>Pre-alert</dt><dd className="cc-cap">{alert?.status || "Not sent"}</dd></div>
              </dl>
            </>
          )}
          {(awake || waitingFeed) && (
            <button type="button" className="cc-btn primary" onClick={openFeed}>
              <Radio size={15} /> Open live feed
            </button>
          )}
        </article>
        {IDLE_UNITS.map((id) => (
          <article key={id} className="cc-unit idle">
            <header>
              <span className="cc-unit-icon"><Ambulance size={18} /></span>
              <strong>{id}</strong>
              <span className="cc-pill">Standby</span>
            </header>
          </article>
        ))}
      </aside>

      <section className="cc-map" aria-label="Scene map">
        <div ref={mapRef} className="cc-map-canvas" />
        <CaseTimeline data={caseData} reroute={reroute} facilities={facilities} />
        <ul className="cc-legend">
          <li><i className="scene" />Unit</li>
          <li><i className="dest" />Destination</li>
          <li><i className="divert" />Diversion</li>
          <li><i />Hospital</li>
        </ul>

        {waitingFeed && !dismissed && (
          <div className="cc-incoming" role="alert">
            <span className="cc-pulse"><Video size={20} /></span>
            <div>
              <strong>Incoming live feed</strong>
              <p>MED-7 · Virginia Beach</p>
            </div>
            <button type="button" className="cc-btn primary" onClick={openFeed}>View feed</button>
            <button type="button" className="cc-x" aria-label="Dismiss" onClick={() => setDismissed(true)}><X size={16} /></button>
          </div>
        )}

        {reroute && (
          <div className={`cc-reroute ${reroute.status}`} role="status">
            <div>
              <p className="cc-eyebrow">Reroute · {reasonLabel}</p>
              <p className="cc-path">
                <s>{reroute.from_short}</s> <span aria-hidden="true">→</span> <b>{reroute.to_short}</b>
                <em>{reroute.eta_minutes} min</em>
              </p>
              <p className="cc-reason">{reroute.reason}</p>
            </div>
            {reroute.status === "proposed" && (
              <button type="button" className="cc-btn primary" disabled={busy} onClick={() => act("reroute")}>
                Approve and ask crew
              </button>
            )}
            {reroute.status === "awaiting_medic" && <span className="cc-status wait">Waiting for crew to confirm</span>}
            {reroute.status === "done" && <span className="cc-status ok">Confirmed · pre-alert sent</span>}
            {reroute.status === "declined" && <span className="cc-status">Declined by crew</span>}
          </div>
        )}
      </section>

      <aside className="cc-side">
        {error && <p className="cc-error">{error}</p>}
        <section className="cc-hospitals">
          <h2>Receiving hospitals</h2>
          <ul>
            {facilities.map((f) => {
              const diverted = !!f.simulated_status?.diversion;
              const chosen = destId === f.id;
              return (
                <li key={f.id} className={`${chosen ? "dest" : ""} ${diverted ? "diverted" : ""}`}>
                  <span className="cc-eta">{Math.round(f.route?.eta_minutes ?? 0)}<small>min</small></span>
                  <div>
                    <strong title={f.name}>{f.short}</strong>
                    <p>
                      {diverted ? "On diversion" : `${f.simulated_status?.ed_beds ?? "—"} ED beds`}
                      {!diverted && f.simulated_status?.stroke_ready ? " · Stroke" : ""}
                      {chosen ? " · Destination" : ""}
                    </p>
                  </div>
                  <button type="button" className="cc-btn quiet" disabled={busy} onClick={() => act("diversion", { facility_id: f.id, on: !diverted })}>
                    {diverted ? "Lift" : "Divert"}
                  </button>
                </li>
              );
            })}
          </ul>
        </section>

        <section className="cc-feed">
          <div className="cc-tabs" role="tablist">
            <button type="button" role="tab" aria-selected={tab === "channel"} onClick={() => setTab("channel")}>Crew channel</button>
            <button type="button" role="tab" aria-selected={tab === "activity"} onClick={() => setTab("activity")}>
              Activity{openFollowups.length > 0 && <b>{openFollowups.length}</b>}
            </button>
          </div>

          {tab === "channel" ? (
            <>
              <div className="cc-scroll" aria-live="polite">
                {messages.length === 0 && <p className="cc-empty">Messages to MED-7 are read into the crew's earpiece.</p>}
                {messages.map((m, i) => (
                  <article key={`${m.at}-${i}`} className={`cc-msg ${m.from}`}>
                    <header>{m.from === "fhos" ? "FHOS" : m.from === "medic" ? "MED-7" : "Dispatch"} · {clock(m.at)}</header>
                    <p>{m.text}</p>
                  </article>
                ))}
                <div ref={threadEnd} />
              </div>
              <form className="cc-compose" onSubmit={sendMessage}>
                <input value={draft} onChange={(e) => setDraft(e.target.value)} placeholder="Message MED-7" maxLength={200} aria-label="Message MED-7" />
                <button type="submit" className="cc-btn primary" aria-label="Send" disabled={busy || !draft.trim()}><Send size={15} /></button>
              </form>
            </>
          ) : (
            <div className="cc-scroll">
              {openFollowups.map((f) => (
                <div key={f.id} className="cc-event followup">
                  <p>{f.reason || "Follow-up"}</p>
                  <button type="button" className="cc-btn quiet" disabled={busy} onClick={() => handleFollowup(f.id)}>Handle</button>
                </div>
              ))}
              {activity.length === 0 && openFollowups.length === 0 && <p className="cc-empty">Nothing yet.</p>}
              {activity.map((a, i) => (
                <div key={a.id || `${a.at}-${i}`} className="cc-event">
                  <time>{clock(a.at)}</time>
                  <p>{a.text}</p>
                </div>
              ))}
            </div>
          )}
        </section>
      </aside>
    </div>
  );
}
