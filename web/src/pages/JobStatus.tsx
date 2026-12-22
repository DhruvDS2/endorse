import { ReactNode, useEffect, useState } from "react";
import { getJson } from "../api";
import { Job, useJob } from "./evalsApi";

// The newest eval job while it is still running, so a reload picks it back up. `ended` is the last job
// that stopped, so `busy` tells whether a new one can start.
export function useJobSlot() {
  const [id, setId] = useState<string | null>(null);
  const [ended, setEnded] = useState<string | null>(null);
  useEffect(() => {
    getJson<Job[]>("/api/evals/jobs").then(
      (jobs) => jobs[0]?.status === "running" && setId((cur) => cur ?? jobs[0].id),
      () => undefined,
    );
  }, []);
  return { id, setId, busy: id !== null && id !== ended, end: (job: Job) => setEnded(job.id) };
}

export default function JobStatus({ id, dark, onEnd, done }: {
  id: string;
  dark?: boolean;
  onEnd?: (job: Job) => void;
  done?: (job: Job) => ReactNode;
}) {
  const { job, error } = useJob(id);
  const status = job?.status;
  useEffect(() => {
    if (job && status !== "running") onEnd?.(job);
  }, [status, job?.id]);
  const tone = dark ? " dark" : "";
  if (error) return <p className={`ev-job${tone} bad`} role="alert">Could not read job {id} ({error}).</p>;
  if (!job) return <p className={`ev-job${tone}`} role="status">Starting eval job…</p>;
  return (
    <div className={`ev-job${tone}${job.status === "failed" ? " bad" : ""}`} role="status" aria-live="polite">
      <div className="ev-job-head">
        <span className={`pill ${job.status === "finished" ? "lime" : job.status === "running" ? "yellow" : "outline"}`}>
          {job.status === "running" ? "Running" : job.status === "finished" ? "Finished" : "Failed"}
        </span>
        <span className="mono small-text ev-args">python -m evals.run {job.args.join(" ")}</span>
      </div>
      {job.status === "failed" && <p className="ev-job-msg">{job.message || `exited with code ${job.exit_code}`}</p>}
      {job.status === "finished" && done?.(job)}
      {job.status === "running" && job.tail.length > 0 && <pre className="ev-tail">{job.tail.slice(-8).join("\n")}</pre>}
    </div>
  );
}
