import { useEffect, useRef, useState } from "react";
import { useFetch } from "../api";
import { ErrorState, Pill, Skeleton } from "../components/bits";
import { plural, send } from "./evalsApi";
import "../styles/evals.css";

interface SopSummary {
  name: string;
  title: string;
  path: string;
  rules: number | null;
  tests: number;
  ran: number;
  passed: number;
  error: string;
}

interface TestRow {
  case_id: string | null;
  rule: string;
  when: string;
  outcome: string;
  example: string;
  last_run: { passed: boolean; runs: number } | null;
}

interface SopDetail extends SopSummary {
  text: string;
  run_id: string | null;
  test_rows: TestRow[];
}

const OUTCOMES: Record<string, string> = {
  verified: "Verified",
  review_field: "Review · field",
  escalate_rule: "Escalate · rule",
  pending_uw: "Pending UW",
  no_change: "No change",
};

function status(s: SopSummary) {
  if (s.error) return "front matter needs a fix";
  if (!s.tests) return "no tests generated";
  if (!s.ran) return "not run yet";
  const fresh = s.tests - s.ran;
  const result = s.passed === s.ran ? (fresh ? `${s.ran} pass` : "all pass") : `${s.passed} of ${s.ran} pass`;
  return fresh ? `${result} · ${fresh} new` : result;
}

function LastRun({ row }: { row: TestRow }) {
  if (!row.case_id) return <Pill>No case template</Pill>;
  if (!row.last_run) return <Pill>Not run</Pill>;
  return row.last_run.passed ? <Pill tone="lime">Pass</Pill> : <Pill tone="red">Fail</Pill>;
}

function Tests({ sop }: { sop: SopDetail }) {
  const rows = sop.test_rows;
  const built = rows.filter((r) => r.case_id);
  const passed = built.filter((r) => r.last_run?.passed).length;
  const fresh = rows.filter((r) => !r.last_run).length;
  return (
    <div className="card table-wrap flush">
      <div className="panel-head sop-tests-head">
        <h2>Tests generated from this SOP · {built.length}</h2>
        <span className="muted small-text">
          one per rule branch · {passed} pass · {fresh} new or not run
          {sop.run_id ? ` · last sop run ${sop.run_id}` : " · no sop run yet"}
        </span>
      </div>
      <table className="t sop-table">
        <thead>
          <tr>
            <th scope="col">Branch</th>
            <th scope="col">Example input</th>
            <th scope="col">Expected</th>
            <th scope="col">Last run</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.rule} className={row.last_run ? "" : "ev-new"}>
              <th scope="row">
                <span className="mono sop-rule">{row.rule === "happy_path" ? "Happy path" : row.rule}</span>
                <span className="ev-sub">{row.when}</span>
              </th>
              <td>{row.example || <span className="muted">{row.case_id ? "–" : "no generated case for this rule yet"}</span>}</td>
              <td>{OUTCOMES[row.outcome] ?? row.outcome}</td>
              <td><LastRun row={row} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Editor({ sop, onSaved, onDirty }: {
  sop: SopDetail;
  onSaved: (msg: string) => void;
  onDirty: (dirty: boolean) => void;
}) {
  const [draft, setDraft] = useState(sop.text);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const dirty = draft !== sop.text;

  useEffect(() => {
    onDirty(dirty);
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  const save = async () => {
    setSaving(true);
    setError("");
    try {
      const res = await send<{ case_ids: string[]; rules: number }>("PUT", `/api/sops/${sop.name}`, { text: draft });
      onSaved(`Saved ${sop.path} · ${plural(res.rules, "rule")} · regenerated ${plural(res.case_ids.length, "test")}.`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="card sop-editor">
      <div className="sop-head">
        <div>
          <h2 className="sop-title">{sop.title}</h2>
          <div className="muted small-text">
            <span className="mono">{sop.path}</span> · the agent reads this text at run time, no code per SOP
          </div>
        </div>
        <div className="actions">
          {dirty && <span className="pill yellow sop-dirty">Edited · unsaved</span>}
          {dirty && <button className="btn" onClick={() => { setDraft(sop.text); setError(""); }}>Discard</button>}
          <button className="btn dark" onClick={save} disabled={!dirty || saving}>
            {saving ? "Saving…" : "Save + regenerate tests"}
          </button>
        </div>
      </div>
      {sop.error && !dirty && <p className="state error" role="alert">The file on disk doesn't parse: {sop.error}</p>}
      {error && <p className="state error" role="alert">Not saved: {error}</p>}
      <label className="sr" htmlFor="sop-text">{sop.title} SOP, front matter and prose</label>
      <textarea id="sop-text" className="sop-text" value={draft} spellCheck={false}
        onChange={(e) => setDraft(e.target.value)} rows={Math.min(32, Math.max(14, draft.split("\n").length + 1))} />
      <p className="muted small-text">
        The front matter between the <span className="mono">---</span> lines lists each rule as id, when and outcome
        (verified, review_field, escalate_rule, pending_uw, no_change). Saving checks it, writes the file and
        regenerates one test per rule.
      </p>
    </div>
  );
}

export default function Sops() {
  const list = useFetch<{ run_id: string | null; sops: SopSummary[] }>("/api/sops");
  const [picked, setPicked] = useState("");
  const [message, setMessage] = useState("");
  const sops = list.data?.sops ?? [];
  const name = picked || sops[0]?.name || "";
  const detail = useFetch<SopDetail>(name ? `/api/sops/${name}` : null);
  const sop = detail.data && detail.data.name === name ? detail.data : null;
  const dirty = useRef(false);

  const pick = (next: string) => {
    if (next === name) return;
    if (dirty.current && sop && !window.confirm(`Discard your unsaved edits to ${sop.title}?`)) return;
    dirty.current = false;
    setMessage("");
    setPicked(next);
  };

  const saved = (msg: string) => {
    setMessage(msg);
    detail.reload();
    list.reload();
  };

  return (
    <section className="page enter">
      <div className="rq-head">
        <h1>SOPs</h1>
        <div className="muted">The procedures the agent follows, in plain English</div>
      </div>
      {list.error && <div className="card"><ErrorState what="the SOPs" error={list.error} reload={list.reload} /></div>}
      {!list.error && !list.data && <div className="card"><Skeleton label="Loading SOPs…" /></div>}
      {list.data && sops.length === 0 && <p className="state card">No SOPs found in sops/.</p>}
      {sops.length > 0 && (
        <div className="sop-layout">
          <nav className="sop-nav" aria-label="SOPs">
            {sops.map((s) => (
              <button key={s.name} className={`sop-item${s.name === name ? " on" : ""}`} aria-current={s.name === name}
                onClick={() => pick(s.name)}>
                <span className="sop-item-title">{s.title}</span>
                <span className="sop-item-sub">
                  {s.rules === null ? "–" : plural(s.rules, "rule")} · {plural(s.tests, "test")} · {status(s)}
                </span>
              </button>
            ))}
          </nav>
          <div className="sop-main">
            {message && <p className="sop-saved" role="status">{message}</p>}
            {detail.error && <div className="card"><ErrorState what="this SOP" error={detail.error} reload={detail.reload} /></div>}
            {!detail.error && !sop && <div className="card"><Skeleton label="Loading SOP…" /></div>}
            {sop && (
              <>
                <Editor key={sop.name} sop={sop} onSaved={saved} onDirty={(d) => { dirty.current = d; }} />
                <Tests sop={sop} />
              </>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
