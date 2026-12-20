import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useShell } from "../shell";
import { reduced } from "../grow";
import { ErrorState, Skeleton, StatusPill, formatTime } from "../components/bits";

const CHIPS = [
  ["all", "All", ""],
  ["running", "Running", "chip-plain"],
  ["review", "Needs review", "chip-yellow"],
  ["done", "Done", "chip-lime"],
  ["escalated", "Escalated", "chip-plain"],
] as const;

export default function Inbox({ under }: { under: boolean }) {
  const { cases, query, suffix, setOrigin } = useShell();
  const navigate = useNavigate();
  const open = (id: string) => {
    if (!reduced()) {
      // The case view puts the inbox back at this scroll itself when it closes.
      history.scrollRestoration = "manual";
      setOrigin({ id, scroll: scrollY, suffix });
    }
    navigate(`/cases/${id}${suffix}`);
  };
  const [filter, setFilter] = useState("all");
  const q = query.trim().toLowerCase();
  const all = [...(cases.data ?? [])].sort((a, b) => b.received.localeCompare(a.received));
  const searched = all.filter(
    (c) => !q || [c.case_id, c.customer ?? "", c.title, c.policy_id, c.status].some((v) => v.toLowerCase().includes(q)),
  );
  const count = (id: string) => (id === "all" ? searched.length : searched.filter((c) => c.status === id).length);
  const rows = filter === "all" ? searched : searched.filter((c) => c.status === filter);
  return (
    <section className={`page enter${under ? " under" : ""}`} aria-hidden={under || undefined}>
      <div className="case-head">
        <div>
          <h1>Inbox</h1>
          <div className="muted">Every customer email, newest first</div>
        </div>
      </div>
      <div className="chips" role="group" aria-label="Filter by status">
        {CHIPS.map(([id, label, cls]) => (
          <button key={id} className={`filter ${cls} ${id === "all" ? "chip-dark" : ""}`} aria-pressed={filter === id} onClick={() => setFilter(id)}>
            {label} · {cases.data ? count(id) : "–"}
          </button>
        ))}
      </div>
      <div className="card">
        {cases.loading && <Skeleton label="Loading cases…" />}
        {cases.error && <ErrorState what="cases" error={cases.error} reload={cases.reload} />}
        {!cases.loading && !cases.error && rows.length === 0 && (
          <p className="state">{q || filter !== "all" ? "No cases match that filter." : "No cases here yet."}</p>
        )}
        {rows.length > 0 && (
          <div className="table-wrap flush">
            <table className="t inbox-t">
              <thead>
                <tr>
                  <th scope="col">Case</th>
                  <th scope="col">Customer</th>
                  <th scope="col">Request</th>
                  <th scope="col">Policy</th>
                  <th scope="col">Confidence</th>
                  <th scope="col">Status</th>
                  <th scope="col">Received</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((c) => (
                  <tr key={c.case_id} data-case={c.case_id} className={c.low_confidence ? "low" : ""} onClick={() => open(c.case_id)}>
                    <th scope="row" className="mono small-text">
                      <button className="row-link" onClick={(e) => { e.stopPropagation(); open(c.case_id); }}>{c.case_id}</button>
                    </th>
                    <td>{c.customer ?? "–"}</td>
                    <td>{c.title}</td>
                    <td className="mono small-text">{c.policy_id || "–"}</td>
                    <td className={c.low_confidence ? "warn" : ""}>
                      {c.min_confidence === null ? "–" : `${c.min_confidence.toFixed(2)}${c.low_confidence ? " low" : ""}`}
                    </td>
                    <td><StatusPill status={c.status} /></td>
                    <td className="muted">{c.received ? formatTime(c.received) : "–"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
      {cases.data && <div className="muted small-text foot-note">Showing {rows.length} of {all.length}</div>}
    </section>
  );
}
