import { ReactNode } from "react";

const PILL: Record<string, string> = {
  done: "lime",
  Verified: "lime",
  Recovered: "lime",
  review: "yellow",
  "Needs review": "yellow",
  Paused: "yellow",
  failed: "outline",
  rejected: "outline",
  escalated: "red",
  "waiting for agent": "yellow",
  Failed: "outline",
};

export function Pill({ children, tone }: { children: ReactNode; tone?: string }) {
  return <span className={`pill ${tone ?? "grey"}`}>{children}</span>;
}

export function StatusPill({ status }: { status: string }) {
  return <Pill tone={PILL[status]}>{status.charAt(0).toUpperCase() + status.slice(1)}</Pill>;
}

export function ResultPill({ result }: { result: string }) {
  return <Pill tone={PILL[result]}>{result}</Pill>;
}

export function Skeleton({ label }: { label: string }) {
  return <p className="state" role="status">{label}</p>;
}

export function ErrorState({ what, error, reload }: { what: string; error: string; reload: () => void }) {
  return (
    <p className="state error" role="alert">
      Could not load {what} ({error}). Is `make api` running?{" "}
      <button className="btn small" onClick={reload}>Retry</button>
    </p>
  );
}

export function formatTime(ts: string) {
  const d = new Date(ts.includes("T") ? ts : ts.replace(" ", "T"));
  if (isNaN(d.getTime())) return ts || "–";
  const day = d.toDateString() === new Date().toDateString() ? "" : `${d.toLocaleDateString([], { month: "short", day: "numeric" })}, `;
  return day + d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}
