import { useEffect, useState } from "react";
import { api } from "../api";

/** Open on the unit's phone: sends its position while this page stays open. */
export default function Gps() {
  const [on, setOn] = useState(false);
  const [status, setStatus] = useState("Location is off.");

  useEffect(() => {
    if (!on) return undefined;
    if (!navigator.geolocation) {
      setStatus("This device cannot share location.");
      return undefined;
    }
    const id = navigator.geolocation.watchPosition(
      ({ coords }) =>
        api("/api/gps", { method: "POST", body: { lat: coords.latitude, lon: coords.longitude, accuracy: coords.accuracy } })
          .then(() => setStatus(`Sharing. Accuracy ${Math.round(coords.accuracy)} m.`))
          .catch((e) => setStatus(e.message)),
      (e) => setStatus(e.message),
      { enableHighAccuracy: true, maximumAge: 1000 },
    );
    return () => navigator.geolocation.clearWatch(id);
  }, [on]);

  return (
    <main style={{ minHeight: "100%", display: "grid", placeContent: "center", gap: 18, textAlign: "center", padding: 24, background: "#f3ece0", color: "#221d18", font: "16px system-ui" }}>
      <h1>MED-7 location</h1>
      <p role="status">{status}</p>
      <button type="button" onClick={() => { setOn(!on); if (on) setStatus("Location is off."); }}
        style={{ font: "600 18px system-ui", padding: "16px 28px", borderRadius: 999, border: 0, background: "#5b3fd6", color: "#fff" }}>
        {on ? "Stop sharing" : "Share location"}
      </button>
    </main>
  );
}
