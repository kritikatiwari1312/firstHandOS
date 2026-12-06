import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { CONTACT } from "./content";

type Props = { open: boolean; onClose: () => void };

/** Opens the visitor's own email app with the request filled in. Nothing is stored or sent by this site. */
export default function PilotDialog({ open, onClose }: Props) {
  return open ? <PilotForm onClose={onClose} /> : null;
}

function PilotForm({ onClose }: { onClose: () => void }) {
  const titleId = useId();
  const first = useRef<HTMLInputElement>(null);
  const [opened, setOpened] = useState(false);

  useEffect(() => {
    first.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const get = (k: string) => String(f.get(k) ?? "").trim();
    const body = [
      `Name: ${get("name")}`,
      `Work email: ${get("email")}`,
      `Service / hospital: ${get("org")}`,
      `Role: ${get("role")}`,
      "",
      get("note") || "I would like to talk about a pilot of FirstHandOS.",
    ].join("\n");
    window.location.href = `mailto:${CONTACT}?subject=${encodeURIComponent(
      `FirstHandOS pilot: ${get("org")}`,
    )}&body=${encodeURIComponent(body)}`;
    setOpened(true);
  };

  return (
    <div className="dialog-back" role="presentation" onClick={onClose}>
      <div
        className="dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        onClick={(e) => e.stopPropagation()}
      >
        <button type="button" className="dialog-x" aria-label="Close" onClick={onClose}>
          ×
        </button>
        <p className="eyebrow">Prototype · not clinically validated</p>
        <h2 id={titleId}>Talk about a pilot</h2>
        <p className="dialog-lede">
          Tell us about your service. This opens an email to the team with your details filled in.
          This page stores nothing.
        </p>
        {opened ? (
          <div className="dialog-done" role="status">
            <strong>Your email app should be open.</strong>
            <p>
              If it did not open, write to <a href={`mailto:${CONTACT}`}>{CONTACT}</a> and mention
              your service.
            </p>
          </div>
        ) : (
          <form onSubmit={submit}>
            <div className="dialog-row">
              <label>
                Name
                <input ref={first} name="name" required autoComplete="name" />
              </label>
              <label>
                Role
                <input name="role" required placeholder="Paramedic, dispatcher, ED nurse…" />
              </label>
            </div>
            <label>
              Work email
              <input name="email" type="email" required autoComplete="email" />
            </label>
            <label>
              Service / hospital
              <input name="org" required autoComplete="organization" />
            </label>
            <label>
              What would you want to try?
              <textarea name="note" rows={3} placeholder="Optional" />
            </label>
            <button type="submit" className="btn solid wide">
              Open email
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
