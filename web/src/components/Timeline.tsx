import { useEffect, useRef } from "react";
import { TraceEvent, useFetch } from "../api";

const LABEL: Record<TraceEvent["kind"], string> = {
  observe: "Observe",
  decide: "Decide",
  act: "Action",
  verify: "Check",
  recover: "Recovered",
  escalate: "Paused for review",
  done: "Done",
};

export default function Timeline({ caseId, runId, onClose }: { caseId: string; runId: string | null; onClose: () => void }) {
  const trace = useFetch<TraceEvent[]>(runId ? `/api/cases/${caseId}/trace?run=${runId}` : null);
  const closeRef = useRef<HTMLButtonElement>(null);
  const dialogRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    closeRef.current?.focus();
    return () => opener?.focus();
  }, []);

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") {
      e.stopPropagation();
      onClose();
    }
    if (e.key === "Tab") {
      const items = dialogRef.current!.querySelectorAll<HTMLElement>("button, [href], input, select, [tabindex]:not([tabindex='-1'])");
      const first = items[0];
      const last = items[items.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    }
  };

  const events = trace.data ?? [];
  return (
    <div className="backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()} onKeyDown={onKeyDown}>
      <div className="modal" role="dialog" aria-modal="true" aria-label="Agent run timeline" ref={dialogRef}>
        <div className="modal-head">
          <h2>Agent run · {caseId}</h2>
          <button ref={closeRef} className="btn icon" onClick={onClose} aria-label="Close">×</button>
        </div>
        {trace.loading && <p className="state" role="status">Loading timeline…</p>}
        {trace.error && <p className="state error" role="alert">Could not load the trace ({trace.error}).</p>}
        {!trace.loading && !trace.error && events.length === 0 && <p className="state">No trace for this case yet.</p>}
        <ol className="steps">
          {events.map((e, i) => (
            <li key={e.step} className="step" style={{ animationDelay: `${Math.min(i, 8) * 50}ms` }}>
              <span className="time mono">{e.ts.slice(11, 19)}</span>
              <span className={`dot ${e.kind}${e.ok ? "" : " bad"}`} aria-hidden="true" />
              <div>
                <div className="step-title">
                  {LABEL[e.kind]}
                  {!e.ok && <span className="sr"> (failed)</span>}
                </div>
                <div className="step-sum">{[e.input_summary, e.output].filter(Boolean).join(" → ")}</div>
              </div>
            </li>
          ))}
        </ol>
      </div>
    </div>
  );
}
