import { useLayoutEffect, useRef, useState } from "react";
import { Link, Navigate, NavLink, Route, Routes, useLocation, useSearchParams } from "react-router-dom";
import { CaseRow, Mode, RunRow, useFetch } from "./api";
import { Origin, ShellContext } from "./shell";
import { returning, rowButton } from "./grow";
import Inbox from "./pages/Inbox";
import CaseView from "./pages/CaseView";
import Overview from "./pages/Overview";
import ReviewQueue from "./pages/ReviewQueue";
import Traces from "./pages/Traces";
import Evals from "./pages/Evals";
import Sops from "./pages/Sops";
import FaultLab from "./pages/FaultLab";

const NAV = [
  { label: "Overview", to: "/overview", icon: "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z" },
  { label: "Inbox", to: "/inbox", icon: "M3 13l3-8h12l3 8v6H3zM3 13h5l1 2h6l1-2h5" },
  { label: "Review queue", to: "/review", icon: "M12 3a9 9 0 100 18 9 9 0 000-18zM8 12l3 3 5-6" },
  { label: "Traces", to: "/traces", icon: "M3 12h4l3-7 4 14 3-7h4" },
  { label: "Evals", to: "/evals", icon: "M4 20V10M10 20V4M16 20v-7M22 20H2" },
  { label: "SOPs", to: "/sops", icon: "M6 3h9l4 4v14H6zM9 12h7M9 16h7M9 8h3" },
  { label: "Policies", icon: "M12 3l8 3v6c0 4.5-3.4 8-8 9-4.6-1-8-4.5-8-9V6z" },
  { label: "Fault lab", to: "/faults", icon: "M13 2L4 14h7l-1 8 9-12h-7z" },
];

function Icon({ d }: { d: string }) {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
      <path d={d} />
    </svg>
  );
}

function Sidebar({ cases }: { cases: CaseRow[] | null }) {
  const review = cases?.filter((c) => c.status === "review").length ?? 0;
  const badge: Record<string, [number, string] | undefined> = {
    Inbox: cases ? [cases.length, "lime"] : undefined,
    "Review queue": review ? [review, "yellow"] : undefined,
  };
  const { search, pathname } = useLocation();
  const nav = useRef<HTMLElement>(null);
  const [pill, setPill] = useState<{ top: number; left: number; width: number; height: number } | null>(null);
  useLayoutEffect(() => {
    const place = () => {
      const el = nav.current?.querySelector<HTMLElement>("a.active");
      setPill(el ? { top: el.offsetTop, left: el.offsetLeft, width: el.offsetWidth, height: el.offsetHeight } : null);
    };
    place();
    window.addEventListener("resize", place);
    return () => window.removeEventListener("resize", place);
  }, [pathname]);
  return (
    <aside className="sidebar">
      <Link to="/overview" className="logo">
        <span className="logo-mark">
          <svg width="18" height="18" viewBox="0 0 20 20" fill="none" aria-hidden="true">
            <path d="M5 10.5l3 3L15 6.5" stroke="#111" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </span>
        Endorse
      </Link>
      <nav className="nav" aria-label="Main" ref={nav}>
        {pill && <span className="nav-pill" aria-hidden="true" style={pill} />}
        {NAV.map((item) => {
          const b = badge[item.label];
          const pill = b && <span className={`badge ${b[1]}`}>{b[0]}</span>;
          return item.to ? (
            <NavLink key={item.label} to={{ pathname: item.to, search }} className={({ isActive }) => (isActive ? "active" : "")}>
              <Icon d={item.icon} />
              {item.label}
              {pill}
            </NavLink>
          ) : (
            <a key={item.label} aria-disabled="true" role="link" tabIndex={-1} className="disabled">
              <Icon d={item.icon} />
              {item.label}
              {pill}
            </a>
          );
        })}
      </nav>
      <div className="nav foot">
        <a aria-disabled="true" role="link" tabIndex={-1} className="disabled">
          <Icon d="M12 9a3 3 0 100 6 3 3 0 000-6zM12 2v3M12 19v3M2 12h3M19 12h3" />
          Settings
        </a>
      </div>
    </aside>
  );
}

function Topbar({ mode, run, query, setQuery, setParams }: {
  mode: Mode;
  run: string;
  query: string;
  setQuery: (q: string) => void;
  setParams: (mode: Mode, run: string) => void;
}) {
  const health = useFetch<{ ok: boolean; worker_model: string }>("/api/health");
  const runs = useFetch<RunRow[]>(mode === "eval" ? "/api/runs" : null);
  const model = health.data?.worker_model;
  return (
    <header className="topbar card">
      <label className="search" htmlFor="q">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
          <circle cx="11" cy="11" r="7" />
          <path d="M20 20l-4-4" />
        </svg>
        <span className="sr">Search cases</span>
        <input id="q" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search cases, policies…" />
      </label>
      <div className="switch" role="group" aria-label="Data source">
        <button aria-pressed={mode === "live"} onClick={() => setParams("live", "")}>Live</button>
        <button aria-pressed={mode === "eval"} onClick={() => setParams("eval", run)}>Eval run</button>
      </div>
      {mode === "eval" && runs.data && runs.data.length > 0 && (
        <label className="chip-box">
          <span className="sr">Eval run</span>
          <select value={run || runs.data[0].id} onChange={(e) => setParams("eval", e.target.value)}>
            {runs.data.map((r) => (
              <option key={r.id} value={r.id}>
                {r.id} · {r.accuracy.accurate}/{r.accuracy.runs}
              </option>
            ))}
          </select>
        </label>
      )}
      <span className="chip-box" title="Worker model">
        Worker: {health.error ? "API offline" : model || (health.loading ? "…" : "not set")}
      </span>
      <span className="avatar" aria-hidden="true">DS</span>
    </header>
  );
}

export default function App() {
  const [params, setParams] = useSearchParams();
  const { pathname } = useLocation();
  const [query, setQuery] = useState("");
  const mode: Mode = params.get("mode") === "eval" ? "eval" : "live";
  const run = params.get("run") ?? "";
  const suffix = mode === "eval" ? `?mode=eval${run ? `&run=${run}` : ""}` : "";
  const cases = useFetch<CaseRow[]>(`/api/cases${suffix}`);
  const [origin, setOrigin] = useState<Origin | null>(null);
  const held = !!origin && pathname === `/cases/${origin.id}` && origin.suffix === suffix;

  useLayoutEffect(() => {
    if (pathname === "/inbox") {
      if (origin) scrollTo(0, origin.scroll);
      if (returning.id) rowButton(returning.id)?.focus();
      returning.id = "";
    }
    if (origin && !held) setOrigin(null);
  }, [pathname, held]);

  useLayoutEffect(() => {
    if (!origin) history.scrollRestoration = "auto";
  }, [origin]);

  const setSource = (m: Mode, r: string) => setParams(m === "eval" ? (r ? { mode: m, run: r } : { mode: m }) : {});

  return (
    <ShellContext.Provider value={{ mode, run, query, suffix, cases, origin, held, setOrigin }}>
      <div className="app">
        <Sidebar cases={cases.data} />
        <div className="main">
          <Topbar mode={mode} run={run} query={query} setQuery={setQuery} setParams={setSource} />
          <div key={origin ? "/inbox" : pathname} className="strip" aria-hidden="true" />
          <div className="stage">
            {(pathname === "/inbox" || held) && <Inbox under={held} />}
            <Routes>
              <Route path="/" element={<Navigate to="/overview" replace />} />
              <Route path="/overview" element={<Overview />} />
              <Route path="/inbox" element={null} />
              <Route path="/cases/:id" element={<CaseView />} />
              <Route path="/review" element={<ReviewQueue />} />
              <Route path="/traces" element={<Traces />} />
              <Route path="/evals" element={<Evals />} />
              <Route path="/sops" element={<Sops />} />
              <Route path="/faults" element={<FaultLab />} />
              <Route path="*" element={<Navigate to="/overview" replace />} />
            </Routes>
          </div>
        </div>
      </div>
    </ShellContext.Provider>
  );
}
