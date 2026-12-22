import { useEffect, useState } from "react";
import { getJson } from "../api";

export interface Agg {
  runs: number | null;
  passed: number | null;
  pass_k_passed: number | null;
  pass_k_groups: number | null;
  duplicates: number | null;
  unintended_changes: number | null;
  correct_outcome: number | null;
  cost_usd: number | null;
  verified_changes: number | null;
  cost_per_verified_change: number | null;
  by_outcome: Record<string, { runs: number; correct: number }>;
}

export type Rate = { passed: number | null; runs: number | null };

export interface RunInfo {
  id: string;
  agent: string;
  models: string[];
  set: string;
  split: string;
  k: number | null;
  cases: number;
  faults: string[];
  created: string;
  passed: number | null;
  total: number | null;
}

export interface SelectedRun extends RunInfo, Omit<Agg, "passed"> {
  graders: { name: string; passes: number; runs: number }[];
  by_fault: Record<string, Rate>;
}

export type TableRow =
  | { key: string; run_id: null }
  | ({ key: string; run_id: string; model: string; k: number | null; by_fault: Record<string, Rate> } & Agg);

export interface EvalSummary {
  runs: RunInfo[];
  run: SelectedRun | null;
  rows: TableRow[];
  faults: string[];
  regression_saved: number;
}

export interface Job {
  id: string;
  status: "running" | "finished" | "failed";
  exit_code: number | null;
  run_id: string | null;
  message: string;
  tail: string[];
  args: string[];
  started: string;
}

export const MODELS = ["claude-sonnet-5-5", "claude-haiku-5-5", "claude-opus-5-5"];
export const PAID = ["baseline", "endorse"];

export async function send<T>(method: string, url: string, body: unknown): Promise<T> {
  const res = await fetch(url, { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!res.ok) {
    const detail = (await res.json().catch(() => ({}))).detail;
    throw new Error(typeof detail === "string" ? detail : `${res.status} ${res.statusText}`);
  }
  return res.json();
}

export function useJob(id: string | null) {
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!id) {
      setJob(null);
      return;
    }
    let live = true;
    let timer = 0;
    const poll = () =>
      getJson<Job>(`/api/evals/jobs/${id}`).then(
        (j) => {
          if (!live) return;
          setJob(j);
          setError("");
          if (j.status === "running") timer = window.setTimeout(poll, 1500);
        },
        (e: Error) => live && setError(e.message),
      );
    poll();
    return () => {
      live = false;
      window.clearTimeout(timer);
    };
  }, [id]);
  return { job, error };
}

export function pct(num: number | null | undefined, den: number | null | undefined) {
  return num == null || !den ? "–" : `${Math.round((num / den) * 100)}%`;
}

export function frac(num: number | null | undefined, den: number | null | undefined) {
  return num == null || !den ? "" : `${num}/${den}`;
}

export function count(n: number | null | undefined) {
  return n == null ? "–" : String(n);
}

export function money(n: number | null | undefined, digits = 3) {
  return n == null ? "–" : `$${n.toFixed(digits)}`;
}

export function modelName(model: string) {
  const m = /^claude-([a-z]+)-(\d+)-(\d+)$/.exec(model);
  return m ? `${m[1][0].toUpperCase()}${m[1].slice(1)} ${m[2]}.${m[3]}` : model;
}

export function agentLabel(agent: string, models: string[]) {
  if (agent === "baseline") return "v0 naive loop (baseline)";
  if (agent === "endorse") return models.length ? `Endorse · ${models.map(modelName).join(", ")}` : "Endorse";
  if (agent === "scripted") return "Scripted agent";
  return agent || "Unknown agent";
}

export function plural(n: number, word: string, many = `${word}s`) {
  return `${n} ${n === 1 ? word : many}`;
}

export function clockTime(seconds: number) {
  if (seconds < 60) return `${seconds.toFixed(1)}s`;
  return `${Math.floor(seconds / 60)}m ${Math.round(seconds % 60)}s`;
}
