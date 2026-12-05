import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import "./login.css";

export default function Login({ me, onSignedIn }) {
  const google = useRef(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const send = (path, body) => {
    setBusy(true);
    setError("");
    api(path, { method: "POST", body })
      .then(onSignedIn)
      .catch((e) => setError(e.message))
      .finally(() => setBusy(false));
  };

  useEffect(() => {
    if (!me.google_client_id) return undefined;
    const script = document.createElement("script");
    script.src = "https://accounts.google.com/gsi/client";
    script.async = true;
    script.onload = () => {
      window.google.accounts.id.initialize({
        client_id: me.google_client_id,
        callback: (r) => {
          window.history.replaceState(null, "", "/own");
          send("/api/auth/google", { credential: r.credential });
        },
      });
      window.google.accounts.id.renderButton(google.current, { size: "large", width: 320, shape: "pill", text: "signin_with" });
    };
    document.head.appendChild(script);
    return () => script.remove();
  }, [me.google_client_id]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <main className="lg">
      <section className="lg-card">
        <img className="lg-logo" src="/logo.png" alt="FHOS" />
        <h1>FirstHandOS</h1>
        <p>Both hands on the patient. The ER already knows.</p>
        {me.guest && (
          <button type="button" className="lg-run" disabled={busy} onClick={() => send("/api/auth/guest")}>
            See it run live
          </button>
        )}
        {me.uploads && me.google_client_id && (
          <>
            <div className="lg-or">sign in to upload a clip or use your webcam</div>
            <div ref={google} className="lg-google" />
          </>
        )}
        {error && <p className="lg-error" role="alert">{error}</p>}
      </section>
    </main>
  );
}
