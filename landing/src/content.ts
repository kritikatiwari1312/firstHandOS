export const LIVE = "https://firsthandos-326060179175.us-central1.run.app";
export const REPO = "https://github.com/shreyash-sharma/firstHandOS";
export const CONTACT = "shreyash.sharma78@gmail.com";

export const MARQUEE = [
  "Draft v3 before the doors open",
  "Human Confirm is the only send",
  "Unknown stays Unknown",
  "Ack ≠ bay ready",
  "Camera + voice → numbered handover",
  "Virginia Beach General · stroke case",
];

export const ALERTS = [
  { kind: "Pre-alert sent", text: "Draft v1 · Virginia Beach General · ETA 9 min" },
  { kind: "Acknowledged", text: "Sam Okonkwo accepted v1" },
  { kind: "Bay ready", text: "Resus bay 2 prepared before arrival" },
] as const;

export const STATS = [
  { value: 3, prefix: "", suffix: "", label: "spoken sentences from the medic to a sent pre-alert" },
  { value: 2, prefix: "", suffix: " yeses", label: "needed before anyone is rerouted: dispatch, then the medic" },
  { value: 0.036, prefix: "$", suffix: "", label: "of Gemini per measured 45-second clip", decimals: 3 },
  { value: 25, prefix: "", suffix: "", label: "automated tests on the safety rules" },
] as const;

export const FAQ = [
  {
    q: "What if the medic says something wrong?",
    a: "Facts are shown with the moment they came from, and the crew approves a numbered draft before anything is sent. Nothing finalizes without a human yes.",
  },
  {
    q: "Where does the audio and camera go?",
    a: "Into the case record for that run. This site never uploads patient footage. The live demo is a private recorded stroke case.",
  },
  {
    q: "Is Confirm the same as bay ready?",
    a: "No. Confirm sends the draft. Acknowledge accepts that version. Bay ready is a separate nurse signal.",
  },
  {
    q: "What stays Unknown?",
    a: "Anything not captured. FirstHandOS does not invent vitals or last-seen times to look complete.",
  },
  {
    q: "Can Gemini reroute the truck?",
    a: "No. Gemini can name the next stroke center. Dispatch approves, then the medic says Confirm. Neither yes is skipped.",
  },
  {
    q: "Is this ready for real patients?",
    a: "No. It is a prototype and has not been clinically validated. Patients, hospitals and capacity in the demo are synthetic.",
  },
] as const;
