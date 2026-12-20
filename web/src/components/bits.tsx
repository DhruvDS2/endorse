import { ReactNode } from "react";

const PILL: Record<string, string> = {
  done: "lime",
  Verified: "lime",
  Recovered: "lime",
  review: "yellow",
  "Needs review": "yellow",
  Paused: "yellow",
  escalated: "yellow",
  failed: "outline",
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
