import { useEffect, useRef, useState } from "react";
import * as maplibregl from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import "maplibre-gl/dist/maplibre-gl.css";
import "./arrival.css";
import { api } from "../api";

maplibregl.setWorkerUrl(workerUrl);

const TRIP_SECONDS = 90; // the road trip is played back faster than real time (see README)
const tiles = (layer) => ({
  type: "raster",
  tileSize: 256,
  tiles: [`https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/${layer}/MapServer/tile/{z}/{y}/{x}`],
});
const STYLE = {
  version: 8,
  sources: { base: { ...tiles("World_Light_Gray_Base"), attribution: "Tiles © Esri · OSM" }, labels: tiles("World_Light_Gray_Reference") },
  layers: [
    { id: "base", type: "raster", source: "base" },
    { id: "labels", type: "raster", source: "labels" },
  ],
};

function pointAt(route, share) {
  const lengths = route.slice(1).map((p, i) => Math.hypot(p[0] - route[i][0], p[1] - route[i][1]));
  let left = share * lengths.reduce((a, b) => a + b, 0);
  for (let i = 0; i < lengths.length; i++) {
    if (left <= lengths[i]) {
      const k = lengths[i] ? left / lengths[i] : 0;
      const at = [0, 1].map((j) => route[i][j] + (route[i + 1][j] - route[i][j]) * k);
      return { at, done: [...route.slice(0, i + 1), at] };
    }
    left -= lengths[i];
  }
  return { at: route[route.length - 1], done: route };
}

const line = (coordinates) => ({ type: "Feature", geometry: { type: "LineString", coordinates } });

function pin(className, text) {
  const el = document.createElement("div");
  el.className = `at-pin ${className}`;
  el.innerHTML = `<i></i><span>${text}</span>`;
  return el;
}

export default function AmbulanceTracker({ facility, since, eta }) {
  const box = useRef(null);
  const [share, setShare] = useState(0);
  const [gps, setGps] = useState(null); // a fresh fix from the unit's phone replaces the replay
  const route = facility?.route?.geometry;
  const started = Date.parse(since) || Date.now();

  useEffect(() => {
    if (!box.current || !route?.length) return undefined;
    const bounds = route.reduce((b, p) => b.extend(p), new maplibregl.LngLatBounds());
    const map = new maplibregl.Map({ container: box.current, style: STYLE, bounds, fitBoundsOptions: { padding: 56 } });
    const unit = new maplibregl.Marker({ element: pin("unit", "MED-7") }).setLngLat(route[0]).addTo(map);
    new maplibregl.Marker({ element: pin("goal", facility.short) }).setLngLat(route[route.length - 1]).addTo(map);
    const watch = new ResizeObserver(() => {
      map.resize();
      map.fitBounds(bounds, { padding: 56, duration: 0 });
    });
    watch.observe(box.current);
    map.on("load", () => {
      map.addSource("todo", { type: "geojson", data: line(route) });
      map.addSource("done", { type: "geojson", data: line([route[0], route[0]]) });
      map.addLayer({ id: "todo", type: "line", source: "todo", paint: { "line-color": "#5b3fd6", "line-width": 5, "line-opacity": 0.35 } });
      map.addLayer({ id: "done", type: "line", source: "done", paint: { "line-color": "#5b3fd6", "line-width": 6 } });
    });
    let fix = null;
    let framed = false;
    const poll = setInterval(() => {
      api("/api/gps").then((r) => {
        fix = r.fix;
        setGps(r.fix);
      }).catch(() => {});
    }, 2000);
    const move = () => {
      if (fix) {
        const here = [fix.lon, fix.lat];
        unit.setLngLat(here);
        if (!framed) map.fitBounds(bounds.extend(here), { padding: 56 });
        framed = true;
        return;
      }
      const next = Math.min(1, Math.max(0, (Date.now() - started) / 1000 / TRIP_SECONDS));
      const { at, done } = pointAt(route, next);
      unit.setLngLat(at);
      map.getSource("done")?.setData(line(done.length > 1 ? done : [at, at]));
      setShare(next);
    };
    const timer = setInterval(move, 200);
    return () => {
      clearInterval(timer);
      clearInterval(poll);
      watch.disconnect();
      map.remove();
    };
  }, [facility?.id, started]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!route?.length) return null;
  const minutes = Math.ceil((eta || facility.route.eta_minutes) * (1 - share));
  let km = ((facility.route.distance_m || 0) * (1 - share)) / 1000;
  if (gps) {
    const [lon, lat] = route[route.length - 1];
    km = Math.hypot((lat - gps.lat) * 111, (lon - gps.lon) * 111 * Math.cos((lat * Math.PI) / 180));
  }
  return (
    <div className="at">
      <div className="at-bar">
        <span className="at-live">{gps ? "Live GPS" : "Route replay"}</span>
        <strong>{share >= 1 ? `MED-7 has arrived at ${facility.short}` : `MED-7 → ${facility.short}`}</strong>
        {!gps && <span><b>{minutes}</b> min</span>}
        <span><b>{km.toFixed(1)}</b> km{gps ? " straight line" : ""}</span>
      </div>
      <div className="at-progress"><i style={{ width: `${share * 100}%` }} /></div>
      <div ref={box} className="at-map" />
    </div>
  );
}
