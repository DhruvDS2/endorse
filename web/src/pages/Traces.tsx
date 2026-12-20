import { useState } from "react";
import { useFetch } from "../api";
import { TraceDetail, TraceEv, TraceRun, clock } from "./reviewApi";
import "../styles/traces.css";

const STATUS: Record<string, [string, string]> = {
  done: ["Done", "lime"],
  escalated: ["Paused", "yellow"],
};

function statusOf(status: string): [string, string] {
  return STATUS[status] ?? ["Failed", "red"];
}

const key = (r: TraceRun) => `${r.run_id}/${r.case_id}/${r.fault}/${r.k}`;
const url = (r: TraceRun) => `/api/traces/${r.run_id}/${r.case_id}?fault=${encodeURIComponent(r.fault)}&k=${r.k}`;

function snapshot(events: TraceEv[], step: number) {
  return [...events].reverse().find((e) => e.kind === "observe" && e.step <= step) ?? null;
}

function Detail({ run }: { run: TraceRun }) {
  const { data, error, loading, reload } = useFetch<TraceDetail>(url(run));
  const [picked, setPicked] = useState<number | null>(null);
  if (loading) return <p className="state card tr-state" role="status">Loading the trace…</p>;
  if (error || !data) {
    return (
      <p className="state error card tr-state" role="alert">
        Could not load this trace ({error}). <button className="btn small" onClick={reload}>Retry</button>
      </p>
    );
  }
  const events = data.events;
  const step = picked ?? events[events.length - 1]?.step ?? 0;
  const seen = snapshot(events, step);
  return (
    <div className="stack">
      <div className="card tr-head">
        <div>
          <div className="mono small-text muted">{data.run_id}</div>
          <div className="tr-name">{data.case_id} · {data.title}</div>
        </div>
        <div className="tr-nums">
          <span><strong>{data.steps}</strong> steps</span>
          <span><strong>{data.recoveries}</strong> {data.recoveries === 1 ? "recovery" : "recoveries"}</span>
          <span><strong>{clock(data.seconds)}</strong></span>
          <span><strong>${data.cost_usd.toFixed(3)}</strong></span>
        </div>
      </div>
      <div className="tr-cols">
        <div className="card tr-steps">
          <h2>Steps</h2>
          {events.length === 0 && <p className="state">No steps were recorded for this run.</p>}
          {events.map((e) => (
            <button
              key={e.step}
              className={`tr-step ${e.kind}${e.step === step ? " on" : ""}`}
              aria-pressed={e.step === step}
              onClick={() => setPicked(e.step)}
            >
              <span className="mono small-text muted">{e.ts.slice(11, 19)}</span>
              <span className={`tr-kind ${e.kind}`}>{e.kind}</span>
              <span>{[e.input_summary, e.output].filter(Boolean).join(" → ")}</span>
            </button>
          ))}
        </div>
        <div className="tr-saw">
          <div className="tr-saw-head"><span>What the agent saw · step {step}</span></div>
          {seen ? <pre>{seen.output}</pre> : <p>No page snapshot recorded for this step.</p>}
        </div>
      </div>
    </div>
  );
}

export default function Traces() {
  const list = useFetch<TraceRun[]>("/api/traces");
  const [sel, setSel] = useState("");
  const runs = list.data ?? [];
  const current = runs.find((r) => key(r) === sel) ?? runs[0];
  return (
    <section className="page enter">
      <div className="rq-head">
        <h1>Traces</h1>
        <div className="muted">Every agent run, step by step: what it saw, what it did, what it checked</div>
      </div>
      {list.loading && <p className="state" role="status">Loading runs…</p>}
      {list.error && (
        <p className="state error" role="alert">
          Could not load runs ({list.error}). Is `make api` running?{" "}
          <button className="btn small" onClick={list.reload}>Retry</button>
        </p>
      )}
      {list.data && runs.length === 0 && <p className="state card tr-state">No runs yet. Run the evals to record traces.</p>}
      {current && (
        <div className="tr-layout">
          <nav className="card tr-list" aria-label="Runs">
            <div className="tr-list-head">Runs · {runs.length}</div>
            {runs.map((r) => {
              const [label, tone] = statusOf(r.status);
              const on = r === current;
              return (
                <button key={key(r)} className={`tr-run${on ? " on" : ""}`} aria-current={on} onClick={() => setSel(key(r))}>
                  <span>
                    <span className="mono small-text tr-id">{r.run_id}</span>
                    <span className="small-text tr-sub">{r.case_id} · {r.model || "–"} · {r.fault}</span>
                  </span>
                  <span className={`tr-pill ${tone}`}>{label}</span>
                </button>
              );
            })}
          </nav>
          <Detail key={key(current)} run={current} />
        </div>
      )}
    </section>
  );
}
