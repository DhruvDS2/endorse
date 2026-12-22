import { useCallback, useEffect, useState } from "react";

declare const __PANEL_URL__: string;
export const PANEL_URL = __PANEL_URL__;

export type Mode = "live" | "eval";

export interface CaseRow {
  case_id: string;
  title: string;
  policy_id: string;
  customer: string | null;
  min_confidence: number | null;
  low_confidence: boolean;
  status: string;
  received: string;
}

export interface OverviewData {
  range: string;
  unit: "hour" | "day";
  handled: { percent: number | null; handled: number; closed: number };
  duplicates: { count: number | null; run: string | null; recoveries: number | null };
  review: { count: number; oldest: string | null };
  cost: { usd: number | null; per_case: number | null; cap: number };
  bars: { label: string; done: number; recovered: number; review: number }[] | null;
  activity: { ts: string; case_id: string; tone: string; text: string; detail: string }[];
}

export interface RunRow {
  id: string;
  agent: string;
  model: string;
  faults: string[];
  created: string;
  accuracy: { accurate: number; runs: number };
}

export type Change = { type: string } & Record<string, string | number | boolean>;

export interface ChangeRequest {
  case_id: string;
  policy_id: string;
  requester_email: string;
  effective_date: string;
  changes: Change[];
  confidence: Record<string, number>;
  missing: string[];
  notes: string;
}

export interface Check {
  ok: boolean;
  text: string;
}

export interface LedgerRow {
  step: number;
  change: string;
  pre_check: Check | null;
  action: string;
  read_back: Check | null;
  recovered: number;
  result: "Verified" | "Recovered" | "Needs review" | "Failed";
}

export interface Snapshot {
  policy: Record<string, string | number>;
  drivers: { first: string; last: string; dob: string; license_no: string; license_state: string; relation: string }[];
  vehicles: { vin: string; year: number; make: string; model: string; value_cents: number }[];
  endorsements: { id: string; type: string; effective_date: string; premium_before: number; premium_after: number }[];
}

export interface ReviewState {
  action: "approve" | "fix" | "reject";
  state: "resumed" | "rejected";
  fields: Record<string, string>;
  note: string;
  ts: string;
}

export interface TimelineEntry {
  time: string;
  kind: string;
  title: string;
  summary: string;
  tone: string;
  ok: boolean;
}

export interface CaseDetail extends CaseRow {
  email: { from: string; to: string; date: string; subject: string; body: string };
  attachments: { name: string; kind: string }[];
  request: ChangeRequest | null;
  confidence_bar: number;
  confidence: Record<string, number>;
  low_fields: string[];
  run: {
    id: string;
    outcome: string;
    reason: string;
    accurate: boolean;
    completed: boolean;
    duplicates: number;
    cost_usd: number;
    steps: number;
    seconds: number;
  } | null;
  recoveries: number;
  policy_before: Snapshot | null;
  policy_after: Snapshot | null;
  ledger: { rows: LedgerRow[]; paused: boolean };
  review: ReviewState | null;
  timeline: TimelineEntry[];
}

export interface TraceEvent {
  case_id: string;
  step: number;
  ts: string;
  kind: "observe" | "decide" | "act" | "verify" | "recover" | "escalate" | "done";
  input_summary: string;
  output: string;
  ok: boolean;
}

export async function getJson<T>(url: string): Promise<T> {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
  return res.json();
}

export async function postReview(
  id: string,
  body: { action: string; fields?: Record<string, string> },
): Promise<ReviewState> {
  const res = await fetch(`/api/cases/${id}/review`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`${res.status} ${(await res.json().catch(() => ({}))).detail ?? res.statusText}`);
  return res.json();
}

export function useFetch<T>(url: string | null) {
  const [state, setState] = useState<{ data: T | null; error: string; loading: boolean }>({
    data: null,
    error: "",
    loading: url !== null,
  });
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (url === null) return;
    let live = true;
    setState((s) => ({ ...s, error: "", loading: true }));
    getJson<T>(url).then(
      (data) => live && setState({ data, error: "", loading: false }),
      (e: Error) => live && setState({ data: null, error: e.message, loading: false }),
    );
    return () => {
      live = false;
    };
  }, [url, tick]);
  const reload = useCallback(() => setTick((t) => t + 1), []);
  return { ...state, reload };
}
