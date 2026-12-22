import { FormEvent, useState } from "react";
import { useParams } from "react-router-dom";
import { CaseDetail, Change, ChangeRequest, LedgerRow, PANEL_URL, Snapshot, postReview, useFetch } from "../api";
import { useShell } from "../shell";
import { useGrow } from "../grow";
import { Pill, ResultPill } from "../components/bits";
import Tabs from "../components/Tabs";
import Timeline from "../components/Timeline";

const CHANGE_NAME: Record<string, string> = {
  address: "Address change",
  add_driver: "Add driver",
  remove_driver: "Remove driver",
  replace_vehicle: "Replace vehicle",
  mailing_address: "Mailing address change",
  name_correction: "Name correction",
};
const FIELD_LABEL: Record<string, string> = { license_no: "License #", old_vin: "Old VIN", new_vin: "New VIN", dob: "DOB", zip: "ZIP" };

// Only a case still waiting on a person asks for fields. Once a run has finished, low fields are just history.
const waiting = (detail: CaseDetail) => detail.status === "review";
const label = (key: string) => FIELD_LABEL[key] ?? key.charAt(0).toUpperCase() + key.slice(1).replace(/_/g, " ");
const money = (cents: number) => `$${(cents / 100).toLocaleString("en-US", { minimumFractionDigits: 2 })}`;
const show = (v: unknown) => (v === "" || v === undefined || v === null ? "–" : typeof v === "boolean" ? (v ? "Yes" : "No") : String(v));

function Card({ title, aside, children }: { title: string; aside?: React.ReactNode; children: React.ReactNode }) {
  return (
    <div className="card panel">
      <div className="panel-head">
        <h2>{title}</h2>
        {aside}
      </div>
      {children}
    </div>
  );
}

function Skeleton() {
  return (
    <div className="stack" role="status" aria-label="Loading case">
      <div className="skeleton" style={{ height: 70 }} />
      <div className="skeleton" style={{ height: 120 }} />
      <div className="skeleton" style={{ height: 260 }} />
    </div>
  );
}

function Attachment({ id, a }: { id: string; a: { name: string; kind: string } }) {
  const href = `/api/cases/${id}/attachments/${encodeURIComponent(a.name)}`;
  return (
    <div className="attach">
      {a.kind === "image" && (
        <a href={href} target="_blank" rel="noreferrer">
          <img src={href} alt={`Attachment ${a.name}`} />
        </a>
      )}
      <div className="attach-row">
        <a href={href} target="_blank" rel="noreferrer">{a.name}</a>
        <span className="muted">{a.kind}</span>
      </div>
    </div>
  );
}

function ChangeBlock({ index, change, detail, result, fixes, setFix }: {
  index: number;
  change: Change;
  detail: CaseDetail;
  result: string;
  fixes: Record<string, string>;
  setFix: (path: string, value: string) => void;
}) {
  const conf = detail.request!.confidence;
  const keys = Object.keys(change).filter((k) => k !== "type");
  const paused = waiting(detail) && keys.some((k) => detail.low_fields.includes(`changes.${index}.${k}`));
  return (
    <div className={`change${paused ? " paused" : ""}`}>
      <div className="change-head">
        <span>{index + 1} · {CHANGE_NAME[change.type] ?? change.type}</span>
        {paused ? <Pill tone="yellow">Paused</Pill> : result && <ResultPill result={result} />}
      </div>
      <div className="fields">
        {keys.map((k) => {
          const path = `changes.${index}.${k}`;
          const low = detail.low_fields.includes(path);
          const c = conf[path];
          return (
            <div className="field" key={k}>
              <span className="muted">{label(k)}</span>
              <span className={k.includes("license") || k.includes("vin") ? "mono" : ""}>{show(change[k])}</span>
              <span className={`conf${low ? " low" : ""}`}>{c === undefined ? (low ? "missing" : "") : c.toFixed(2)}</span>
              {low && waiting(detail) && (
                <div className="fix">
                  <label htmlFor={path}>Type the {label(k).toLowerCase()} {c === undefined ? "(not found)" : `(confidence ${c.toFixed(2)})`}</label>
                  <input id={path} className="mono" value={fixes[path] ?? ""} onChange={(e) => setFix(path, e.target.value)} />
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

function TopBlock({ request, detail, fixes, setFix }: {
  request: ChangeRequest;
  detail: CaseDetail;
  fixes: Record<string, string>;
  setFix: (path: string, value: string) => void;
}) {
  const keys = ["policy_id", "requester_email", "effective_date"] as const;
  return (
    <div className="change">
      <div className="change-head"><span>Request</span></div>
      <div className="fields">
        {keys.map((k) => {
          const low = detail.low_fields.includes(k);
          const c = request.confidence[k];
          return (
            <div className="field" key={k}>
              <span className="muted">{label(k)}</span>
              <span className={k === "requester_email" ? "" : "mono"}>{show(request[k])}</span>
              <span className={`conf${low ? " low" : ""}`}>{c === undefined ? "" : c.toFixed(2)}</span>
              {low && waiting(detail) && (
                <div className="fix">
                  <label htmlFor={k}>Type the {label(k).toLowerCase()}</label>
                  <input id={k} className="mono" value={fixes[k] ?? ""} onChange={(e) => setFix(k, e.target.value)} />
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

function names(s: Snapshot) {
  return s.drivers.map((d) => `${d.first} ${d.last}`);
}

function PolicyTable({ before, after }: { before: Snapshot; after: Snapshot }) {
  const addr = (s: Snapshot) => `${s.policy.garaging_street}, ${s.policy.garaging_city} ${s.policy.garaging_state} ${s.policy.garaging_zip}`;
  const dBefore = names(before);
  const dAfter = names(after);
  const added = dAfter.filter((n) => !dBefore.includes(n));
  const removed = dBefore.filter((n) => !dAfter.includes(n));
  const veh = (s: Snapshot) => s.vehicles.map((v) => `${v.year} ${v.make} ${v.model}`);
  const vBefore = veh(before);
  const vAfter = veh(after);
  const ids = after.endorsements.map((e) => e.id);
  const dup = new Set(ids).size !== ids.length;
  const pb = Number(before.policy.premium_cents);
  const pa = Number(after.policy.premium_cents);
  const rows: { name: string; before: React.ReactNode; after: React.ReactNode; changed: boolean; check: string }[] = [
    { name: "Address", before: addr(before), after: addr(after), changed: addr(before) !== addr(after), check: addr(before) !== addr(after) ? "Changed" : "No change" },
    {
      name: "Drivers",
      before: dBefore.map((n) => <div key={n} className={removed.includes(n) ? "strike" : ""}>{n}</div>),
      after: dAfter.map((n) => <div key={n}>{added.includes(n) ? `+ ${n}` : n}</div>),
      changed: added.length + removed.length > 0,
      check: added.length + removed.length ? `${added.length} added, ${removed.length} removed` : "No change",
    },
    {
      name: "Vehicles",
      before: vBefore.map((n) => <div key={n}>{n}</div>),
      after: vAfter.map((n) => <div key={n}>{n}</div>),
      changed: vBefore.join() !== vAfter.join(),
      check: vBefore.join() !== vAfter.join() ? "Changed" : "No change",
    },
    { name: "Premium (6 mo)", before: money(pb), after: money(pa), changed: pb !== pa, check: pb !== pa ? "Re-rated" : "No change" },
    {
      name: "Endorsements",
      before: `${before.endorsements.length} this term`,
      after: ids.length ? ids.join(", ") : "0 this term",
      changed: ids.length !== before.endorsements.length,
      check: dup ? "Duplicate ids" : "No duplicates",
    },
  ];
  return (
    <div className="table-wrap">
      <table className="t">
        <thead>
          <tr><th scope="col">Field</th><th scope="col">Before</th><th scope="col">After</th><th scope="col">Check</th></tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.name}>
              <th scope="row">{r.name}</th>
              <td className={r.changed ? "muted" : ""}>{r.before}</td>
              <td className={r.changed ? "positive" : ""}>{r.after}</td>
              <td>{r.check}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Cell({ c }: { c: LedgerRow["pre_check"] }) {
  if (!c) return <span className="muted">–</span>;
  return <>{c.ok ? "✓ " : "✗ "}{c.text}</>;
}

export default function CaseView() {
  const { id = "" } = useParams();
  const { suffix, mode, run } = useShell();
  const detail = useFetch<CaseDetail>(`/api/cases/${id}${suffix}`);
  const d = detail.data;
  const [fixes, setFixes] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const [timeline, setTimeline] = useState(false);
  const { sheet, body, back, close, grown } = useGrow(id);

  const setFix = (path: string, value: string) => setFixes((f) => ({ ...f, [path]: value }));

  async function send(action: "approve" | "reject") {
    setBusy(true);
    setProblem("");
    const typed = Object.fromEntries(Object.entries(fixes).filter(([, v]) => v.trim() !== "").map(([k, v]) => [k, v.trim()]));
    const fields = action === "approve" ? typed : {};
    try {
      await postReview(id, { action: action === "approve" && Object.keys(fields).length ? "fix" : action, fields });
      detail.reload();
    } catch (e) {
      setProblem((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const onApprove = (e: FormEvent) => {
    e.preventDefault();
    send("approve");
  };

  const frame = (head: React.ReactNode, actions: React.ReactNode, children: React.ReactNode) => (
    <section ref={sheet} className="case-sheet" aria-live="polite">
      <div ref={body} className={`case-body${grown ? "" : " enter"}`}>
        <header className="case-head">
          <div className="stack tight">
            <div className="crumb">
              <button ref={back} className="row-link" aria-label="Back to Inbox" onClick={close}>Inbox</button> / Case <span className="mono">{id}</span>
            </div>
            {head}
          </div>
          {actions}
        </header>
        {children}
      </div>
    </section>
  );

  if (detail.loading && !d) return frame(null, null, <Skeleton />);
  if (detail.error || !d) {
    return frame(
      null,
      null,
      <div className="card panel" role="alert">
        <h2>Could not load case {id}</h2>
        <p className="muted">{detail.error || "Unknown error"}</p>
        <div><button className="btn" onClick={detail.reload}>Retry</button></div>
      </div>,
    );
  }

  const request = d.request;
  const confs = Object.values(d.confidence);
  const avg = confs.length ? (confs.reduce((a, b) => a + b, 0) / confs.length).toFixed(2) : "–";
  const rows = d.ledger.rows;
  const verified = rows.filter((r) => r.result === "Verified" || r.result === "Recovered").length;
  const pausedRows = rows.filter((r) => r.result === "Needs review").length;
  const writes = rows.filter((r) => r.result !== "Needs review");
  const needsReview = waiting(d);
  const reviewText = d.run?.reason
    || d.low_fields.map((p) => `${label(p.split(".").pop()!)} (${d.confidence[p]?.toFixed(2) ?? "missing"})`).join(", ")
    || "The agent paused this case";
  let writeIndex = 0;
  const resultFor = (i: number) => {
    // A change paused on a low field has no write unless the run went on to finish.
    const unwritten = d.run?.outcome !== "done" && Object.keys(d.request!.changes[i]).some((k) => d.low_fields.includes(`changes.${i}.${k}`));
    return unwritten ? "" : writes[writeIndex++]?.result ?? "";
  };
  const received = d.email.date || d.received;

  return frame(
    <>
      <h1>{d.title}</h1>
      <div className="muted">
        Policy <span className="mono">{d.policy_id || "–"}</span>
        {received && <> · received {received}</>}
        {mode === "eval" && <> · eval run {d.run?.id ?? run}</>}
      </div>
    </>,
    <div className="actions">
      <button className="btn" onClick={() => send("reject")} disabled={busy || d.review?.state === "rejected"}>Reject</button>
      <a className="btn" href={`${PANEL_URL}/policy/${d.policy_id}`} target="_blank" rel="noreferrer">Open in PolicyDesk</a>
    </div>,
    <>
      {problem && <p className="state error" role="alert">{problem}</p>}

      <div className="stats">
        <div className="stat lime">
          <span className="stat-label">Avg confidence</span>
          <span className="stat-value">{avg}</span>
          <span className="stat-sub">
            {request ? `${d.low_fields.length} ${d.low_fields.length === 1 ? "field" : "fields"} below the ${d.confidence_bar} bar` : "No extracted request yet"}
          </span>
        </div>
        <div className="stat white">
          <span className="stat-label">Changes</span>
          <span className="stat-value">{request ? request.changes.length : "–"}</span>
          <div className="chips"><span className="chip">{verified} verified</span><span className="chip">{pausedRows} paused</span></div>
        </div>
        <div className="stat yellow">
          <span className="stat-label">Agent run</span>
          {d.run ? (
            <>
              <span className="stat-value">{d.run.steps} steps</span>
              <span className="stat-sub">{d.recoveries} {d.recoveries === 1 ? "recovery" : "recoveries"} · {d.run.duplicates} duplicate {d.run.duplicates === 1 ? "write" : "writes"} · ${d.run.cost_usd.toFixed(3)}</span>
            </>
          ) : (
            <>
              <span className="stat-value">{d.status.charAt(0).toUpperCase() + d.status.slice(1)}</span>
              <span className="stat-sub">No agent run yet</span>
            </>
          )}
        </div>
        {(needsReview || d.review) && (
          <div className="stat black">
            <span className="stat-label">{d.review ? "Review" : "Needs review"}</span>
            {d.review ? (
              <>
                <span className="stat-title">{d.review.state === "rejected" ? "Rejected" : "Resumed"} · waiting for agent</span>
                <span className="stat-sub">{d.review.action} saved {new Date(d.review.ts).toLocaleTimeString()}</span>
              </>
            ) : (
              <>
                <span className="stat-title">{reviewText}</span>
                <button className="btn lime-btn" disabled={busy} onClick={onApprove}>Approve &amp; resume agent</button>
              </>
            )}
          </div>
        )}
      </div>

      <Tabs
        name="case"
        label="Case sections"
        tabs={[
          {
            id: "email",
            label: "Email",
            panel: (
              <Card title="Customer email">
                <div className="muted lines">
                  From {d.email.from}<br />To {d.email.to}<br />Subject <span className="strong">{d.email.subject}</span>
                </div>
                <p className="body">{d.email.body}</p>
                {d.attachments.length === 0 ? <p className="muted">No attachments.</p> : d.attachments.map((a) => <Attachment key={a.name} id={d.case_id} a={a} />)}
              </Card>
            ),
          },
          {
            id: "request",
            label: "Request",
            panel: (
              <Card title="Extracted request">
                {!request ? (
                  <p className="state">Intake hasn't produced a request for this case yet. Run `python -m intake`.</p>
                ) : (
                  <form onSubmit={onApprove} className="stack">
                    <TopBlock request={request} detail={d} fixes={fixes} setFix={setFix} />
                    {request.changes.map((c, i) => (
                      <ChangeBlock key={i} index={i} change={c} detail={d} result={resultFor(i)} fixes={fixes} setFix={setFix} />
                    ))}
                    {request.notes && <p className="muted">{request.notes}</p>}
                  </form>
                )}
              </Card>
            ),
          },
          {
            id: "run",
            label: "Agent run",
            panel: (
              <Card
                title="Agent run · verification ledger"
                aside={<button className="btn dark" disabled={d.timeline.length === 0} onClick={() => setTimeline(true)}>View step-by-step timeline</button>}
              >
                {rows.length === 0 ? (
                  <p className="state">{d.run ? "The agent made no writes in this run." : "No agent run yet. The agent picks this case up once it's connected."}</p>
                ) : (
                  <div className="table-wrap">
                    <table className="t ledger">
                      <thead>
                        <tr><th scope="col">Change</th><th scope="col">Pre-check</th><th scope="col">Action</th><th scope="col">Read-back</th><th scope="col">Result</th></tr>
                      </thead>
                      <tbody>
                        {rows.map((r, i) => (
                          <tr key={r.step} style={{ animationDelay: `${Math.min(i, 6) * 40}ms` }}>
                            <th scope="row">{r.change}</th>
                            <td><Cell c={r.pre_check} /></td>
                            <td className={r.result === "Needs review" ? "muted" : ""}>{r.action}</td>
                            <td><Cell c={r.read_back} /></td>
                            <td><ResultPill result={r.result} /></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </Card>
            ),
          },
          {
            id: "policy",
            label: "Policy",
            panel: (
              <Card title="Policy before → after" aside={d.policy_after && <span className="muted small-text">Read back in a fresh session</span>}>
                {!d.run ? (
                  <p className="state">No agent run yet.</p>
                ) : d.policy_before && d.policy_after ? (
                  <PolicyTable before={d.policy_before} after={d.policy_after} />
                ) : (
                  <p className="state">This run has no read-back.</p>
                )}
              </Card>
            ),
          },
        ]}
      />
      {timeline && <Timeline caseId={d.case_id} entries={d.timeline} hasRun={d.run !== null} onClose={() => setTimeline(false)} />}
    </>,
  );
}
