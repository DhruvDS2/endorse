export interface QueueCase {
  case_id: string;
  title: string;
  type: "missing_field" | "rule_block";
  reason: string;
  customer: string;
  received: string;
  waiting_seconds: number | null;
  partly_done: boolean;
}

export interface Queue {
  waiting: QueueCase[];
  median_clear_seconds: number | null;
  partly_done: number;
  regression: { saved: number; passing: { accurate: number; runs: number } | null };
}

export interface TraceRun {
  run_id: string;
  case_id: string;
  fault: string;
  k: number;
  model: string;
  status: string;
  has_trace: boolean;
}

export interface TraceEv {
  step: number;
  ts: string;
  kind: string;
  input_summary: string;
  output: string;
  ok: boolean;
}

export interface TraceDetail {
  run_id: string;
  case_id: string;
  title: string;
  status: string;
  steps: number;
  recoveries: number;
  seconds: number;
  cost_usd: number;
  events: TraceEv[];
}

export function duration(seconds: number | null) {
  if (seconds === null || seconds === undefined) return "–";
  const s = Math.round(seconds);
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m} min`;
  const h = Math.floor(m / 60);
  if (h < 24) return `${h}h ${m % 60}m`;
  return `${Math.floor(h / 24)}d ${h % 24}h`;
}

export function clock(seconds: number) {
  const s = Math.round(seconds);
  return s < 60 ? `${s}s` : `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, "0")}s`;
}
