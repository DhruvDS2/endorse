import { FormEvent, useState } from "react";
import { useFetch } from "../api";
import { ErrorState, Skeleton } from "../components/bits";
import JobStatus, { useJobSlot } from "./JobStatus";
import {
  EvalSummary, Job, MODELS, PAID, Rate, SelectedRun, TableRow,
  agentLabel, count, frac, modelName, money, pct, plural, send,
} from "./evalsApi";
import "../styles/evals.css";

const GRADERS: Record<string, [string, string]> = {
  right_policy: ["Right policy", "policy # matches request"],
  exact_name: ["Exact name", "incl. suffix (Jr., Sr.)"],
  effective_date_ok: ["Effective date", "the date the customer asked for"],
  premium_consistent: ["Premium", "bound = quoted pro-rata"],
  no_unintended_changes: ["No stray writes", "only expected fields changed"],
  no_duplicate_endorsement: ["No duplicates", "one endorsement per change"],
  correct_outcome: ["Correct outcome", "done, paused, pending or escalated as expected"],
  cited_correct_rule: ["Cited the right rule", "decide steps cite the manual sections"],
};
const CLASSES: [string, string][] = [["escalate_rule", "rule"], ["review_field", "field"], ["pending_uw", "pending UW"]];
const CONDITIONS = ["none", "slow", "popup", "timeout", "false_fail", "false_success", "stale"];
const SETS: [string, string][] = [
  ["original", "Original 40 (C-0001…C-0040)"],
  ["all", "All C- cases"],
  ["sop", "SOP-generated tests"],
  ["regression", "Regression (saved fixes)"],
];

function graderName(name: string) {
  return GRADERS[name]?.[0] ?? name.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
}

const SET_NAMES: Record<string, string> = {
  all: "all C- cases", original: "original 40", sop: "SOP tests", regression: "regression set", listed: "picked cases",
};

function headline(run: SelectedRun) {
  const split = run.split === "all" || !run.split ? "dev + test" : `${run.split} split`;
  return [
    `${plural(run.cases, "case")} × ${plural(run.faults.length, "fault")}${run.faults.includes("false_success") ? " (incl. false success)" : ""}`,
    `k = ${run.k ?? "–"} ${run.k === 1 ? "run" : "runs"}`,
    SET_NAMES[run.set] ?? `set ${run.set || "–"}`,
    split,
  ].join(" · ");
}

function Stat({ tone, label, value, sub }: { tone: string; label: string; value: string; sub: string }) {
  return (
    <div className={`stat ${tone}`}>
      <span className="stat-label">{label}</span>
      <span className="stat-value">{value}</span>
      <span className="stat-sub">{sub}</span>
    </div>
  );
}

function Stats({ run, baseline }: { run: SelectedRun | null; baseline: TableRow | undefined }) {
  const k = run?.k ?? 3;
  const base = baseline && baseline.run_id ? pct(baseline.pass_k_passed, baseline.pass_k_groups) : "–";
  const outcome = run?.by_outcome ?? {};
  return (
    <section className="stats" aria-label="Headline numbers">
      <Stat tone="lime" label={`pass^${k} · ${run ? agentLabel(run.agent, run.models) : "Endorse (Sonnet)"}`}
        value={run ? pct(run.pass_k_passed, run.pass_k_groups) : "–"}
        sub={`${k === 1 ? "right on its one run" : `right in all ${k} runs`} · baseline ${base}`} />
      <Stat tone="white" label="Bad writes" value={`${count(run?.duplicates)} / ${count(run?.unintended_changes)}`}
        sub="duplicates / unintended field changes" />
      <Stat tone="yellow" label="Correct escalation" value={run ? pct(run.correct_outcome, run.runs) : "–"}
        sub={CLASSES.map(([c, l]) => `${l} ${frac(outcome[c]?.correct, outcome[c]?.runs) || "–"}`).join(" · ")} />
      <Stat tone="black" label="Cost per verified change" value={money(run?.cost_per_verified_change)}
        sub="BPO benchmark ~$3–6 (aggregator)" />
    </section>
  );
}

function Cell({ num, den, note }: { num: number | null | undefined; den: number | null | undefined; note?: string }) {
  const f = frac(num, den);
  return (
    <td>
      {pct(num, den)}
      {f && <span className="ev-sub">{f}{note ? ` · ${note}` : ""}</span>}
    </td>
  );
}

function rowLabel(row: TableRow, saved: number): [string, string] {
  const model = row.run_id ? modelName(row.model) : "";
  switch (row.key) {
    case "baseline": return ["v0 naive loop (baseline)", "every case × every fault"];
    case "sonnet": return [`Endorse · ${model || "Sonnet 5.5"} · all`, "every case × every fault"];
    case "haiku": return [`Endorse · ${model || "Haiku 5.5"} · subset`, "original 40, fault none"];
    case "opus": return [`Endorse · ${model || "Opus 5.5"} · subset`, "original 40, fault none"];
    default: return [`Regression set · ${plural(saved, "saved fix", "saved fixes")}`, "cases frozen from reviewer fixes"];
  }
}

function Results({ data, pick }: { data: EvalSummary; pick: (id: string) => void }) {
  return (
    <div className="card table-wrap flush">
      <table className="t ev-table">
        <caption className="sr">Results by agent, each from its newest matching run</caption>
        <thead>
          <tr>
            <th scope="col">Agent</th>
            <th scope="col">pass@1</th>
            <th scope="col">pass^k</th>
            <th scope="col">Duplicates</th>
            <th scope="col">Unintended changes</th>
            <th scope="col">Correct escalation</th>
            <th scope="col">$ / verified</th>
          </tr>
        </thead>
        <tbody>
          {data.rows.map((row) => {
            const [label, scope] = rowLabel(row, data.regression_saved);
            return (
              <tr key={row.key} className={row.key === "sonnet" ? "ev-main" : ""}>
                <th scope="row">
                  {label}
                  {row.run_id ? (
                    <button className="row-link" onClick={() => pick(row.run_id!)}>
                      run {row.run_id}
                    </button>
                  ) : (
                    <span className="ev-sub">{scope} · no run yet</span>
                  )}
                </th>
                {row.run_id ? (
                  <>
                    <Cell num={row.passed} den={row.runs} />
                    <Cell num={row.pass_k_passed} den={row.pass_k_groups} note={row.k ? `k=${row.k}` : ""} />
                    <td>{count(row.duplicates)}</td>
                    <td>{count(row.unintended_changes)}</td>
                    <Cell num={row.correct_outcome} den={row.runs} />
                    <td>{money(row.cost_per_verified_change)}</td>
                  </>
                ) : (
                  [1, 2, 3, 4, 5, 6].map((i) => <td key={i}>–</td>)
                )}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function Graders({ run }: { run: SelectedRun | null }) {
  return (
    <div className="panel">
      <div className="panel-head">
        <h2>Graders · run on every case</h2>
        {run && <span className="muted small-text">{agentLabel(run.agent, run.models)} · run {run.id}</span>}
      </div>
      {!run || run.graders.length === 0 ? (
        <p className="state">{run ? "This run has no grader results." : "No grader results until an eval has run."}</p>
      ) : (
        <ul className="ev-graders">
          {run.graders.map((g) => (
            <li key={g.name} className={g.passes < g.runs ? "miss" : ""}>
              <div className="ev-grader-top">
                <span className="strong">{graderName(g.name)}</span>
                <span className="ev-rate">{pct(g.passes, g.runs)}</span>
              </div>
              <div className="muted">{GRADERS[g.name]?.[1] ?? g.name}</div>
              <div className="muted small-text">{g.passes}/{g.runs} runs pass</div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Bar({ rate, tone, title }: { rate: Rate | undefined; tone: string; title: string }) {
  const has = !!rate && !!rate.runs;
  const h = has ? ((rate.passed ?? 0) / rate.runs!) * 100 : 0;
  return <div className={`ev-bar ${tone}${has ? "" : " none"}`} style={{ height: `${h}%` }} title={title} />;
}

function FaultBars({ data }: { data: EvalSummary }) {
  const run = data.run;
  const base = data.rows.find((r) => r.key === "baseline");
  const baseFaults = base && base.run_id ? base.by_fault : {};
  const runFaults = run?.by_fault ?? {};
  const label = run ? agentLabel(run.agent, run.models) : "Endorse";
  const show = (r: Rate | undefined) => (r && r.runs ? `${pct(r.passed, r.runs)} (${r.passed}/${r.runs})` : "not run");
  const any = data.faults.some((f) => baseFaults[f] || runFaults[f]);
  return (
    <div className="panel">
      <div className="panel-head">
        <h2>Accuracy by fault</h2>
        <div className="legend">
          <span><i style={{ background: "#D6D6D0" }} />Baseline</span>
          <span><i style={{ background: "#111111" }} />{label}</span>
        </div>
      </div>
      {any ? (
        <>
          <div className="ev-bars" role="img"
            aria-label={`pass@1 by fault. ${data.faults.map((f) => `${f}: baseline ${show(baseFaults[f])}, ${label} ${show(runFaults[f])}`).join("; ")}`}>
            {data.faults.map((f) => (
              <div className="ev-col" key={f}>
                <div className="ev-pair">
                  <Bar rate={baseFaults[f]} tone="base" title={`Baseline · ${f}: ${show(baseFaults[f])}`} />
                  <Bar rate={runFaults[f]} tone="run" title={`${label} · ${f}: ${show(runFaults[f])}`} />
                </div>
                <span className="mono ev-fault">{f}</span>
                <span className="ev-vals">
                  {pct(baseFaults[f]?.passed, baseFaults[f]?.runs)} · {pct(runFaults[f]?.passed, runFaults[f]?.runs)}
                </span>
              </div>
            ))}
          </div>
          <p className="muted small-text">
            pass@1 per fault: the share of runs that pass every grader. Baseline is the newest baseline run
            {base && base.run_id ? ` (${base.run_id})` : " (none yet)"}; "–" means the fault wasn't in that run.
          </p>
        </>
      ) : (
        <p className="state">No per-fault results yet. Bars fill in once a run covers the fault matrix.</p>
      )}
    </div>
  );
}

function RunPanel({ busy, onStarted }: { busy: boolean; onStarted: (id: string) => void }) {
  const [agent, setAgent] = useState("scripted");
  const [models, setModels] = useState<string[]>(["claude-sonnet-5-5"]);
  const [set, setSet] = useState("original");
  const [k, setK] = useState(3);
  const [faults, setFaults] = useState<string[]>(["none"]);
  const [confirming, setConfirming] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const paid = PAID.includes(agent);
  const toggle = (list: string[], item: string) => (list.includes(item) ? list.filter((x) => x !== item) : [...list, item]);
  const invalid = !faults.length ? "Pick at least one fault." : paid && !models.length ? "Pick at least one model." : "";

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (invalid || busy) return;
    if (paid && !confirming) {
      setConfirming(true);
      return;
    }
    setSending(true);
    setError("");
    try {
      const job = await send<Job>("POST", "/api/evals/run", {
        agent, models: paid ? models : [], set, k, faults, confirm_paid: paid,
      });
      setConfirming(false);
      onStarted(job.id);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setSending(false);
    }
  };

  return (
    <form id="run-evals" className="panel ev-form grow" onSubmit={submit} onChange={() => setConfirming(false)}>
      <h2>Run evals</h2>
      <div className="ev-fields">
        <label className="ev-field">
          <span>Agent</span>
          <select value={agent} onChange={(e) => setAgent(e.target.value)}>
            <option value="scripted">Scripted agent · free pipeline check</option>
            <option value="endorse">Endorse · calls the Claude API</option>
            <option value="baseline">v0 naive loop (baseline) · calls the Claude API</option>
          </select>
        </label>
        <label className="ev-field">
          <span>Case set</span>
          <select value={set} onChange={(e) => setSet(e.target.value)}>
            {SETS.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
          </select>
        </label>
        <label className="ev-field ev-k">
          <span>Runs per case (k)</span>
          <input type="number" min={1} max={10} value={k}
            onChange={(e) => setK(Math.min(10, Math.max(1, Number(e.target.value) || 1)))} />
        </label>
      </div>
      <fieldset className="ev-checks" disabled={!paid}>
        <legend>Models{paid ? "" : " (the scripted agent uses none)"}</legend>
        {MODELS.map((m) => (
          <label key={m}>
            <input type="checkbox" checked={paid && models.includes(m)} onChange={() => setModels(toggle(models, m))} />
            {modelName(m)}
          </label>
        ))}
      </fieldset>
      <fieldset className="ev-checks">
        <legend>Faults (each one is its own run)</legend>
        {CONDITIONS.map((f) => (
          <label key={f} className="mono">
            <input type="checkbox" checked={faults.includes(f)} onChange={() => setFaults(toggle(faults, f))} />
            {f}
          </label>
        ))}
      </fieldset>
      {confirming && (
        <div className="ev-confirm" role="alert">
          <strong>This is a paid run.</strong> {agentLabel(agent, models)} calls the Claude API on every case × fault ×
          k = {k} run, and intake calls it once per case. Press "Start paid run" to go ahead.
        </div>
      )}
      {(error || invalid) && <p className="state error" role="alert">{error || invalid}</p>}
      <div className="actions">
        <button type="submit" className="btn dark" disabled={busy || sending || !!invalid}>
          {sending ? "Starting…" : busy ? "A job is running" : confirming ? "Start paid run" : "Start run"}
        </button>
        {confirming && <button type="button" className="btn" onClick={() => setConfirming(false)}>Cancel</button>}
      </div>
    </form>
  );
}

export default function Evals() {
  const [runId, setRunId] = useState("");
  const { data, error, loading, reload } = useFetch<EvalSummary>(`/api/evals${runId ? `?run=${encodeURIComponent(runId)}` : ""}`);
  const [open, setOpen] = useState(false);
  const slot = useJobSlot();
  const run = data?.run ?? null;

  const ended = (job: Job) => {
    slot.end(job);
    if (job.run_id) setRunId(job.run_id);
  };

  return (
    <section className="page enter">
      <div className="case-head">
        <div>
          <div className="ev-title">
            <h1>Evals</h1>
            <span className="ev-chip">
              {!data ? "Loading…" : !run ? "No runs yet · numbers fill in after make eval"
                : run.agent === "scripted" ? "Scripted agent · pipeline check, no model calls" : agentLabel(run.agent, run.models)}
            </span>
          </div>
          <div className="muted">{run ? headline(run) : "No eval run to show"}</div>
        </div>
        <div className="actions">
          {data && data.runs.length > 0 && (
            <label className="chip-box ev-picker">
              <span className="sr">Eval run</span>
              <select value={run?.id ?? ""} onChange={(e) => setRunId(e.target.value)}>
                {data.runs.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.id} · {agentLabel(r.agent, r.models)} · {r.passed ?? "–"}/{r.total ?? "–"} pass
                  </option>
                ))}
              </select>
            </label>
          )}
          <button className="btn dark" aria-expanded={open} aria-controls="run-evals" onClick={() => setOpen(!open)}>
            Run evals
          </button>
        </div>
      </div>
      {open && <RunPanel busy={slot.busy} onStarted={slot.setId} />}
      {slot.id && (
        <JobStatus key={slot.id} id={slot.id} onEnd={ended}
          done={(job) => (
            <p className="ev-job-msg">Results saved as run <span className="mono">{job.run_id}</span>, shown below.</p>
          )} />
      )}
      {error && <div className="card"><ErrorState what="eval results" error={error} reload={reload} /></div>}
      {!error && !data && loading && <div className="card"><Skeleton label="Loading eval results…" /></div>}
      {data && (
        <>
          <Stats run={run} baseline={data.rows.find((r) => r.key === "baseline")} />
          <Results data={data} pick={setRunId} />
          <Graders run={run} />
          <FaultBars data={data} />
        </>
      )}
    </section>
  );
}
