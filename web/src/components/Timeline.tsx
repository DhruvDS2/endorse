import { useEffect, useRef } from "react";
import { TimelineEntry } from "../api";

export default function Timeline({ caseId, entries, hasRun, onClose }: { caseId: string; entries: TimelineEntry[]; hasRun: boolean; onClose: () => void }) {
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

  return (
    <div className="backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()} onKeyDown={onKeyDown}>
      <div className="modal" role="dialog" aria-modal="true" aria-label="Agent run timeline" ref={dialogRef}>
        <div className="modal-head">
          <h2>Agent run · {caseId}</h2>
          <button ref={closeRef} className="btn icon" onClick={onClose} aria-label="Close">×</button>
        </div>
        <ol className="steps">
          {entries.map((e, i) => (
            <li key={i} className="step" style={{ animationDelay: `${Math.min(i, 8) * 40}ms` }}>
              <span className="time mono">{e.time}</span>
              <span className={`dot ${e.tone}${e.ok ? "" : " bad"}`} aria-hidden="true" />
              <div>
                <div className="step-title">
                  {e.title}
                  {!e.ok && <span className="sr"> (failed)</span>}
                </div>
                <div className="step-sum">{e.summary}</div>
              </div>
            </li>
          ))}
        </ol>
        {!hasRun && (
          <p className="state">{entries.length ? "No agent run yet. The agent picks this case up once it's connected." : "Intake hasn't run on this case yet."}</p>
        )}
      </div>
    </div>
  );
}
