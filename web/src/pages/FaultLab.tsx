import { useState } from "react";
import { Link } from "react-router-dom";
import { useFetch } from "../api";
import { ErrorState, Skeleton } from "../components/bits";
import JobStatus, { useJobSlot } from "./JobStatus";
import { Job, MODELS, RunInfo, agentLabel, clockTime, modelName, plural, send } from "./evalsApi";
import "../styles/evals.css";

interface LastRun extends RunInfo {
  case_id: string;
  rows: { fault: string; k: number; status: string; passed: boolean; duplicates: number; seconds: number; recoveries: number }[];
}

interface FaultState {
  active: string[];
  available: string[];
  db: string;
  cases: { case_id: string; title: string }[];
  last_run: LastRun | null;
}

const FAULTS: [string, string, string, string][] = [
  ["slow", "Slow pages", "Every load takes 2–8 seconds.", "waits for the page, never clicks twice"],
  ["popup", "Surprise popup", "A modal covers the form mid-edit.", "dismisses it, re-reads the form"],
  ["timeout", "Session timeout", "Logged out halfway through a form.", "re-login, re-check state, resume"],
  ["false_fail", "False save error", "Save shows an error but the write went through.", "re-read before retrying; no duplicate"],
  ["false_success", "False success", "Bind shows the bound confirmation but nothing was written.", "reads the policy back, sees no change, binds once more"],
  ["stale", "Stale search", "Search results lag one load behind.", "opens the record directly to confirm"],
];
const AGENTS = [{ value: "scripted", label: "Scripted agent · no model" },
  ...MODELS.map((m) => ({ value: m, label: `Endorse · ${modelName(m)}` }))];

function lastRunText(run: LastRun) {
  const rows = run.rows;
  const passed = rows.filter((r) => r.passed).length;
  const recoveries = rows.reduce((n, r) => n + r.recoveries, 0);
  const duplicates = rows.reduce((n, r) => n + r.duplicates, 0);
  const seconds = rows.reduce((n, r) => n + r.seconds, 0) / Math.max(1, rows.length);
  return [
    `${run.case_id} with ${run.faults.join(", ")} → ${passed}/${rows.length} ${rows.length === 1 ? "run" : "runs"} passed`,
    agentLabel(run.agent, run.models),
    plural(recoveries, "recovery", "recoveries"),
    plural(duplicates, "duplicate write"),
    rows.length > 1 ? `${clockTime(seconds)} per run` : clockTime(seconds),
  ].join(" · ");
}

function FaultCard({ id, name, what, fix, on, busy, toggle }: {
  id: string; name: string; what: string; fix: string; on: boolean; busy: boolean; toggle: () => void;
}) {
  return (
    <div className={`fl-card${on ? " on" : ""}`}>
      <div className="fl-top">
        <span className="fl-id mono">{id}</span>
        <span className="fl-state">
          <span className="small-text">{on ? "On" : "Off"}</span>
          <button className="fl-switch" role="switch" aria-checked={on} aria-label={`${name} (${id})`}
            disabled={busy} onClick={toggle}>
            <span />
          </button>
        </span>
      </div>
      <div className="fl-name">{name}</div>
      <div className="fl-what">{what}</div>
      <div className="fl-fix">Agent's answer: {fix}</div>
    </div>
  );
}

function RunBar({ state, slot, onEnd }: { state: FaultState; slot: ReturnType<typeof useJobSlot>; onEnd: (job: Job) => void }) {
  const [caseId, setCaseId] = useState("");
  const [agent, setAgent] = useState("scripted");
  const [confirming, setConfirming] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const chosen = caseId || state.cases[0]?.case_id || "";
  const paid = agent !== "scripted";
  const on = state.active;

  const run = async () => {
    if (paid && !confirming) {
      setConfirming(true);
      return;
    }
    setSending(true);
    setError("");
    try {
      const job = await send<Job>("POST", "/api/evals/run", {
        agent: paid ? "endorse" : "scripted", models: paid ? [agent] : [], cases: [chosen], k: 1,
        faults: on.length ? on : ["none"], confirm_paid: paid,
      });
      setConfirming(false);
      slot.setId(job.id);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSending(false);
    }
  };

  return (
    <section className="fl-run" aria-label="Run one case">
      <div className="fl-run-text">
        <div className="small-text fl-dim">Try it</div>
        <div className="fl-run-title">Run one case with {plural(on.length, "fault")} on</div>
        <div className="small-text fl-dim">
          {on.length > 1 ? "Each fault runs as its own pass, k = 1." : on.length ? "One run, k = 1." : "No faults on, so it runs clean (none), k = 1."}
        </div>
      </div>
      <label className="fl-select">
        <span className="sr">Case</span>
        <select value={chosen} onChange={(e) => { setCaseId(e.target.value); setConfirming(false); }}
          disabled={!state.cases.length}>
          {state.cases.length === 0 && <option value="">No cases in data/cases</option>}
          {state.cases.map((c) => <option key={c.case_id} value={c.case_id}>Case: {c.case_id} · {c.title}</option>)}
        </select>
      </label>
      <label className="fl-select">
        <span className="sr">Agent and model</span>
        <select value={agent} onChange={(e) => { setAgent(e.target.value); setConfirming(false); }}>
          {AGENTS.map((a) => <option key={a.value} value={a.value}>Model: {a.label}</option>)}
        </select>
      </label>
      <div className="actions">
        <button className="btn lime-btn fl-go" onClick={run} disabled={!chosen || slot.busy || sending}>
          {sending ? "Starting…" : slot.busy ? "A job is running" : confirming ? "Start paid run" : "Run case"}
        </button>
        {confirming && <button className="btn fl-cancel" onClick={() => setConfirming(false)}>Cancel</button>}
      </div>
      {confirming && (
        <p className="fl-confirm" role="alert">
          This is a paid run: Endorse on {modelName(agent)} calls the Claude API for {plural(Math.max(1, on.length), "run")},
          plus one intake call for the email.
        </p>
      )}
      {error && <p className="fl-confirm" role="alert">{error}</p>}
      {slot.id && <JobStatus key={slot.id} id={slot.id} dark onEnd={onEnd} />}
    </section>
  );
}

export default function FaultLab() {
  const { data, error, loading, reload } = useFetch<FaultState>("/api/faults");
  const [state, setState] = useState<FaultState | null>(null);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState("");
  const slot = useJobSlot();
  const view = state ?? data;

  const toggle = async (id: string) => {
    if (!view) return;
    const next = view.active.includes(id) ? view.active.filter((f) => f !== id) : [...view.active, id];
    setSaving(true);
    setSaveError("");
    try {
      setState(await send<FaultState>("PUT", "/api/faults", { faults: next }));
    } catch (e) {
      setSaveError((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const ended = (job: Job) => {
    slot.end(job);
    if (job.run_id) {
      setState(null);
      reload();
    }
  };

  const last = view?.last_run;
  return (
    <section className="page enter">
      <div className="rq-head">
        <h1>Fault lab</h1>
        <div className="muted">Break PolicyDesk on purpose and watch the agent recover</div>
      </div>
      {error && <div className="card"><ErrorState what="the fault settings" error={error} reload={reload} /></div>}
      {!error && !view && loading && <div className="card"><Skeleton label="Loading fault settings…" /></div>}
      {view && (
        <>
          <section className="fl-grid" aria-label="Faults">
            {FAULTS.filter(([id]) => view.available.includes(id)).map(([id, name, what, fix]) => (
              <FaultCard key={id} id={id} name={name} what={what} fix={fix} on={view.active.includes(id)}
                busy={saving} toggle={() => toggle(id)} />
            ))}
          </section>
          <p className="muted small-text fl-note" role={saveError ? "alert" : undefined}>
            {saveError ? <span className="fl-error">Could not change faults: {saveError}</span>
              : <>Toggles apply to the live PolicyDesk (<span className="mono">{view.db}</span>) from its next request. A test run below gets its own fresh database with the faults that are on.</>}
          </p>
          <RunBar state={view} slot={slot} onEnd={ended} />
          <div className="card fl-last">
            {last ? (
              <>
                <span className={`pill ${last.rows.every((r) => r.passed) ? "lime" : "yellow"}`}>Last run</span>
                <span>{lastRunText(last)}</span>
                <Link to="/traces" className="fl-trace">Open trace →</Link>
              </>
            ) : (
              <span className="muted">No one-case run yet. Pick a case and press Run case to see how the agent copes.</span>
            )}
          </div>
        </>
      )}
    </section>
  );
}
