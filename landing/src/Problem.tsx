import Counter from "./Counter";
import Reveal from "./Reveal";

const POINTS = [
  {
    value: 42,
    text: "of 108 Gujarat EMTs surveyed said hands-on care kept them from calling a physician at least once in a typical week.",
    cite: "Lindquist et al., Cureus 2016. Convenience sample.",
  },
  {
    value: 11,
    text: "of trauma patients arrived with advance notice at one Indian centre, even after an alert app and training.",
    cite: "Mitra et al., BMJ Open 2020, PMID 32565447.",
  },
] as const;

export default function Problem() {
  return (
    <section id="problem" className="problem">
      <div className="wrap problem-grid">
        <Reveal>
          <p className="eyebrow">The problem</p>
          <h2>
            The person who knows the most has no hands free to say it
            <span className="end-dot">.</span>
          </h2>
          <p className="lede">
            In a stroke, minutes matter. The crew sees the symptoms, the sugar, the pressure and the
            time last seen well. The hospital needs all of it before the doors open.
          </p>
        </Reveal>
        <div className="problem-stats">
          {POINTS.map((p, i) => (
            <Reveal key={p.cite} delay={0.1 + i * 0.12}>
              <figure className="problem-stat">
                <span className="problem-bar" style={{ ["--w" as string]: `${p.value}%` }} aria-hidden />
                <Counter to={p.value} suffix="%" duration={1.8} />
                <figcaption>
                  {p.text}
                  <small>{p.cite}</small>
                </figcaption>
              </figure>
            </Reveal>
          ))}
        </div>
      </div>
    </section>
  );
}
