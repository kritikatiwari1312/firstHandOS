import { useEffect, useState } from "react";
import { Link, Navigate, Route, Routes } from "react-router-dom";
import Login from "./pages/Login.jsx";
import { api } from "./api";
import CommandCenter from "./pages/CommandCenter.jsx";
import Console from "./pages/Console.jsx";
import Unit from "./pages/Unit.jsx";
import Hospital from "./pages/Hospital.jsx";
import Gps from "./pages/Gps.jsx";
import OwnClip from "./pages/OwnClip.jsx";

export default function App() {
  const [me, setMe] = useState(null);
  const refresh = () => api("/api/auth/me").then(setMe).catch(() => setMe({ required: true }));
  useEffect(() => {
    refresh();
  }, []);
  if (!me) return null;
  if (window.location.pathname === "/own" && me.required && (!me.user || me.user === "guest")) return <Login me={me} onSignedIn={refresh} />;
  if (me.required && !me.user) return <Login me={me} onSignedIn={refresh} />;
  const signOut = me.required ? () => api("/api/auth/logout", { method: "POST" }).then(() => window.location.assign("/")) : null;
  const command = <CommandCenter demo={me.demo} onSignOut={signOut} />;
  return (
    <Routes>
      <Route path="/" element={command} />
      <Route path="/console" element={<Console />} />
      <Route path="/unit" element={<Unit />} />
      <Route path="/hospital" element={<Hospital />} />
      <Route path="/gps" element={<Gps />} />
      <Route path="/own" element={<OwnClip />} />
      <Route path="/dispatch" element={command} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export function TopLinks() {
  return (
    <div className="row" style={{ gap: "0.75rem", fontSize: "0.85rem" }}>
      <Link to="/console">Console</Link>
      <Link to="/unit">Body unit</Link>
      <Link to="/hospital">Hospital</Link>
      <Link to="/dispatch">Command</Link>
    </div>
  );
}
