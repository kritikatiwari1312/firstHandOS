import Counter from "./Counter";
import { STATS } from "./content";

export default function Stats() {
  return (
    <section className="stats" aria-label="Key numbers">
      <div className="wrap stats-grid">
        {STATS.map((s) => (
          <p key={s.label}>
            <Counter
              to={s.value}
              prefix={s.prefix}
              suffix={s.suffix}
              decimals={"decimals" in s ? s.decimals : 0}
            />
            <span>{s.label}</span>
          </p>
        ))}
      </div>
    </section>
  );
}
