import { useState } from "react";
import { Link } from "react-router-dom";
import { useFetch } from "../api";
import { useShell } from "../shell";
import { Queue, QueueCase, duration } from "./reviewApi";
import "../styles/review.css";

function Card({ c, suffix }: { c: QueueCase; suffix: string }) {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const block = c.type === "rule_block";
  async function save() {
    setBusy(true);
    setNote("");
    try {
      const res = await fetch(`/api/cases/${c.case_id}/save-as-test`, { method: "POST" });
      if (res.status === 404 || res.status === 405) setNote("Saving as a test isn't available yet");
      else if (!res.ok) setNote(`Could not save as a test (${res.status})`);
      else setNote("Saved as a test");
    } catch {
      setNote("Could not reach the API");
    }
    setBusy(false);
  }
  return (
    <article className="card rq-card">
      <div className="rq-main">
        <div className="rq-title">
          <span className="mono small-text">{c.case_id}</span>
          <strong>{c.title}</strong>
          <span className={`rq-chip ${block ? "block" : "missing"}`}>{block ? "Rule block" : "Missing field"}</span>
        </div>
        <div className="rq-reason">{c.reason}</div>
        <div className="muted small-text">
          {c.customer} · waiting {duration(c.waiting_seconds)}
        </div>
        {note && <div className="rq-note" role="status">{note}</div>}
      </div>
      <div className="actions">
        <Link className="btn" to={`/cases/${c.case_id}${suffix}`}>Open case</Link>
        <button className="btn dark" onClick={save} disabled={busy}>
          {block ? "Hand off + save as test" : "Fix + save as test"}
        </button>
      </div>
    </article>
  );
}

export default function ReviewQueue() {
  const { suffix } = useShell();
  const { data, error, loading, reload } = useFetch<Queue>("/api/review-queue");
  const n = data?.waiting.length ?? 0;
  const reg = data?.regression;
  const passing = reg?.passing ? `${reg.passing.accurate}/${reg.passing.runs}` : "–";
  return (
    <section className="page enter">
      <div className="rq-head">
        <h1>Review queue</h1>
        <div className="muted">{data ? `${n} ${n === 1 ? "case" : "cases"} waiting on a human · oldest first` : "Cases waiting on a human"}</div>
      </div>
      {loading && <p className="state" role="status">Loading the queue…</p>}
      {error && (
        <p className="state error" role="alert">
          Could not load the queue ({error}). Is `make api` running?{" "}
          <button className="btn small" onClick={reload}>Retry</button>
        </p>
      )}
      {data && (
        <>
          <div className="stats">
            <div className="stat yellow"><div className="stat-label">Waiting</div><div className="stat-value">{n}</div></div>
            <div className="stat white"><div className="stat-label">Median time to clear</div><div className="stat-value">{duration(data.median_clear_seconds)}</div></div>
            <div className="stat white"><div className="stat-label">Partly done by agent</div><div className="stat-value">{n ? `${data.partly_done} of ${n}` : "–"}</div></div>
          </div>
          <div className="rq-strip">
            <div className="rq-strip-text">
              <strong>Every fix becomes a test</strong>
              <div>Your correction is frozen as a regression case with its right answer. Evals re-run it on every change.</div>
            </div>
            <div className="rq-counts">
              <span><strong>{reg?.saved ?? 0}</strong> saved tests</span>
              <span><strong>{passing}</strong> passing</span>
            </div>
            <Link to={`/evals${suffix}`}>View in Evals →</Link>
          </div>
          {n === 0 ? (
            <p className="state card rq-empty">Nothing is waiting. Cases the agent pauses on will show up here.</p>
          ) : (
            <div className="stack" style={{ gap: 12 }}>
              {data.waiting.map((c) => <Card key={c.case_id} c={c} suffix={suffix} />)}
            </div>
          )}
        </>
      )}
    </section>
  );
}
