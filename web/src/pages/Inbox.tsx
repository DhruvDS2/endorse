import { useNavigate } from "react-router-dom";
import { useShell } from "../shell";
import { StatusPill } from "../components/bits";

export default function Inbox() {
  const { cases, query, suffix } = useShell();
  const navigate = useNavigate();
  const q = query.trim().toLowerCase();
  const rows = (cases.data ?? []).filter(
    (c) => !q || [c.case_id, c.title, c.policy_id, c.status].some((v) => v.toLowerCase().includes(q)),
  );
  return (
    <section className="page enter">
      <h1>Inbox</h1>
      <div className="card inbox">
        <div className="inbox-head">
          <span>Case</span>
          <span>Request</span>
          <span>Policy</span>
          <span>Status</span>
        </div>
        {cases.loading && <p className="state" role="status">Loading cases…</p>}
        {cases.error && (
          <p className="state error" role="alert">
            Could not load cases ({cases.error}). Is `make api` running?{" "}
            <button className="btn small" onClick={cases.reload}>Retry</button>
          </p>
        )}
        {!cases.loading && !cases.error && rows.length === 0 && (
          <p className="state">{q ? "No cases match that search." : "No cases here yet."}</p>
        )}
        {rows.map((c) => (
          <button key={c.case_id} className="inbox-row" onClick={() => navigate(`/cases/${c.case_id}${suffix}`)}>
            <span className="mono">{c.case_id}</span>
            <span>{c.title}</span>
            <span className="mono small-text">{c.policy_id || "–"}</span>
            <span><StatusPill status={c.status} /></span>
          </button>
        ))}
      </div>
    </section>
  );
}
