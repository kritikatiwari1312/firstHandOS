import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Settings2 } from "lucide-react";
import { api } from "../api";
import FootagePlayer from "../components/FootagePlayer.jsx";
import { Button } from "../components/ui/button.jsx";

export default function Unit() {
  const [unit, setUnit] = useState({ state: "standby", recording: false });
  const [reason, setReason] = useState(null);
  const [clip, setClip] = useState("final.mp4");
  const [settingsOpen, setSettingsOpen] = useState(false);
  const activating = useRef(false);
  const clipRef = useRef("final.mp4");
  const preRoll = useRef([]);

  useEffect(() => {
    const id = setInterval(() => {
      preRoll.current.push({ t: Date.now() });
      if (preRoll.current.length > 30) preRoll.current.shift();
    }, 1000);
    return () => clearInterval(id);
  }, []);

  const onSense = useCallback(
    async ({ clip: c, time, grabFrame }) => {
      if (activating.current || ["activated", "capturing"].includes(unit.state)) return;
      activating.current = true;
      try {
        await api("/api/unit/state", { method: "POST", body: { state: "sensing" } });
        const b64 = grabFrame?.() || "";
        const res = await api("/api/unit/confirm-activation", {
          method: "POST",
          body: { clip: c, timestamp_seconds: time || 2, image_base64: b64 },
        });
        if (clipRef.current !== c) return;
        setUnit(res.unit || res);
        setReason(res.reason || (res.activate ? "Model-confirmed emergency" : "Declined"));
        if (res.activate) {
          const utter = new SpeechSynthesisUtterance("FirstHandOS active. Recording with pre-roll.");
          utter.lang = "en-US";
          speechSynthesis.speak(utter);
        }
      } catch (e) {
        setReason(e.message);
      } finally {
        activating.current = false;
      }
    },
    [unit.state],
  );

  const live = ["activated", "capturing", "sensing"].includes(unit.state);
  const clipMeta =
    clip === "street-normal.mp4"
      ? { negative: true, auto_snapshots: [] }
      : {
          auto_snapshots: [],
          witness_window: null,
          activate_after: 1.2,
          source_segments: [
          ],
        };

  return (
    <div className={`unit-page ${live ? "live" : ""}`}>
      <div className="stage" style={{ flex: 1 }}>
        <FootagePlayer
          playlist={[clip]}
          clip={clip}
          onActivateSense={onSense}
          unit={unit}
          clipMeta={clipMeta}
          sourceLabel={null}
        />
        <div className="vig" />
        <i className="br a" />
        <i className="br b" />
        <i className="br c" />
        <i className="br d" />
        <div className={`wake ${live && unit.state === "activated" ? "on" : ""}`}>
          FirstHandOS active · {reason || "EMS scene detected"}
        </div>
      </div>
      <div className="unit-hud">
        <div className={`rec-dot ${unit.recording || live ? "on" : ""}`} />
        <div className="state-label">{(unit.state || "standby").toUpperCase()}</div>
        <div className="muted">{reason || "Standby · pre-roll only"}</div>
        <div style={{ marginLeft: "auto", display: "flex", gap: 8 }}>
          <Button variant="secondary" size="icon" onClick={() => setSettingsOpen((o) => !o)}>
            <Settings2 size={16} />
          </Button>
          <Button asChild variant="secondary">
            <Link to="/console">Console</Link>
          </Button>
        </div>
      </div>
      {settingsOpen && (
        <div className="card drawer" style={{ position: "fixed" }}>
          <div className="chips">
            {["final.mp4", "street-normal.mp4"].map((name) => (
              <button
                key={name}
                type="button"
                className={`chip ${clip === name ? "active" : ""}`}
                onClick={() => {
                  activating.current = false;
                  setClip(name);
                  clipRef.current = name;
                  setUnit({ state: "standby", recording: false });
                  setReason(null);
                }}
              >
                {name.replace(".mp4", "")}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
