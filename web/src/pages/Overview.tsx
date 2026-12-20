import { useState } from "react";
import { Link } from "react-router-dom";
import { OverviewData, useFetch } from "../api";
import { ErrorState, Skeleton, formatTime } from "../components/bits";

const RANGES = [["today", "Today"], ["7d", "7d"], ["30d", "30d"]] as const;
const DOT: Record<string, string> = { review: "#F7D94C", recovered: "#8DBF2A", done: "#111111", failed: "#B91C1C" };

function Stat({ tone, label, value, sub }: { tone: string; label: string; value: string; sub: string }) {
  return (
    <div className={`stat ${tone}`}>
      <span className="stat-label">{label}</span>
      <span className="stat-value">{value}</span>
      <span className="stat-sub">{sub}</span>
    </div>
  );
}

function money(n: number | null, digits = 2) {
  return n === null ? "–" : `$${n.toFixed(digits)}`;
}

function Stats({ d }: { d: OverviewData }) {
  const { handled, duplicates, review, cost } = d;
  const rec = duplicates.recoveries;
  return (
    <section className="stats" aria-label="Summary">
      <Stat tone="lime" label="Handled by agent" value={handled.percent === null ? "–" : `${handled.percent}%`}
        sub={handled.closed ? `${handled.handled} of ${handled.closed} cases, no human` : "no closed cases yet"} />
      <Stat tone="white" label="Duplicate writes" value={duplicates.count === null ? "–" : String(duplicates.count)}
        sub={duplicates.run === null ? "no results run yet" : rec ? `${rec} recoveries from faults` : `newest run ${duplicates.run}`} />
      <Stat tone="yellow" label="Needs review" value={String(review.count)}
        sub={review.oldest ? `oldest waiting ${review.oldest}` : "nothing waiting"} />
      <Stat tone="black" label={`Cost ${d.range === "today" ? "today" : d.range}`} value={money(cost.usd)}
        sub={cost.usd === null ? `cap ${money(cost.cap, 0)}` : `${money(cost.per_case, 3)} per case · cap ${money(cost.cap, 0)}`} />
    </section>
  );
}

function Bars({ d }: { d: OverviewData }) {
  const max = Math.max(1, ...(d.bars ?? []).map((b) => b.done + b.recovered + b.review));
  const h = (n: number) => (n * 180) / max;
  return (
    <div className="panel wide">
      <div className="panel-head">
        <h2>Cases per {d.unit}</h2>
        <div className="legend">
          <span><i style={{ background: "#111111" }} />Done</span>
          <span><i style={{ background: "#C8F06A" }} />Recovered</span>
          <span><i style={{ background: "#F7D94C" }} />Review</span>
        </div>
      </div>
      {d.bars ? (
        <div className="bars" role="img"
          aria-label={`Cases per ${d.unit}: ${d.bars.map((b) => `${b.label}: ${b.done} done, ${b.recovered} recovered, ${b.review} review`).join("; ")}`}>
          {d.bars.map((b) => (
            <div className="bar" key={b.label}>
              <div className="bar-stack">
                <div style={{ height: h(b.review), background: "#F7D94C" }} />
                <div style={{ height: h(b.recovered), background: "#C8F06A" }} />
                <div style={{ height: h(b.done), background: "#111111" }} />
              </div>
              <span>{b.label}</span>
            </div>
          ))}
        </div>
      ) : (
        <p className="state">No finished cases in this range.</p>
      )}
    </div>
  );
}

function Activity({ d }: { d: OverviewData }) {
  return (
    <div className="panel narrow">
      <h2>Recent activity</h2>
      {d.activity.length === 0 && <p className="state">No activity in this range.</p>}
      <ul className="activity">
        {d.activity.map((a, i) => (
          <li key={i}>
            <span className="dot-sm" style={{ background: DOT[a.tone] ?? "#B8B8B1" }} />
            <div>
              <div>{a.text}</div>
              <div className="muted small-text">{a.detail} · {formatTime(a.ts)}</div>
            </div>
          </li>
        ))}
      </ul>
      <Link to="/inbox" className="strong">Open inbox →</Link>
    </div>
  );
}

export default function Overview() {
  const [range, setRange] = useState<string>("today");
  const { data, error, loading, reload } = useFetch<OverviewData>(`/api/overview?range=${range}`);
  return (
    <section className="page enter">
      <div className="case-head">
        <div>
          <h1>Overview</h1>
          <div className="muted">{RANGES.find((r) => r[0] === range)![1]} · Lone Star Mutual · personal auto</div>
        </div>
        <div className="switch card" role="group" aria-label="Range">
          {RANGES.map(([id, label]) => (
            <button key={id} aria-pressed={range === id} onClick={() => setRange(id)}>{label}</button>
          ))}
        </div>
      </div>
      {error && <div className="card"><ErrorState what="the overview" error={error} reload={reload} /></div>}
      {!error && !data && loading && <div className="card"><Skeleton label="Loading overview…" /></div>}
      {data && (
        <>
          <Stats d={data} />
          <div className="two">
            <Bars d={data} />
            <Activity d={data} />
          </div>
        </>
      )}
    </section>
  );
}
