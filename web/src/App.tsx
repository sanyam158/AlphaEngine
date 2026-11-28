import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, NavLink, Route, Routes } from "react-router-dom";
import { api, unwrap } from "./api/client";
import { Empty, Page } from "./components/ui";
import { shortDate } from "./format";
import BacktestDetailPage from "./pages/BacktestDetail";
import BacktestsPage from "./pages/Backtests";
import DataPage from "./pages/Data";
import GoalPage from "./pages/Goal";
import HomePage from "./pages/Home";
import JournalPage from "./pages/Journal";
import PortfolioPage from "./pages/Portfolio";
import StrategiesPage from "./pages/Strategies";

const NAV = [
  { to: "/", label: "Overview", end: true },
  { to: "/strategies", label: "Strategies" },
  { to: "/backtests", label: "Backtest lab" },
  { to: "/goal", label: "Goal planner" },
  { to: "/journal", label: "Journal" },
  { to: "/data", label: "Data health" },
];

type Theme = "light" | "dark" | null;

function readTheme(): Theme {
  try {
    const t = localStorage.getItem("ae-theme");
    return t === "light" || t === "dark" ? t : null;
  } catch {
    return null;
  }
}

function ThemeToggle() {
  const [theme, setTheme] = useState<Theme>(readTheme);
  useEffect(() => {
    const root = document.documentElement;
    if (theme) root.setAttribute("data-theme", theme);
    else root.removeAttribute("data-theme");
    try {
      if (theme) localStorage.setItem("ae-theme", theme);
      else localStorage.removeItem("ae-theme");
    } catch {
      /* storage unavailable: theme just won't persist */
    }
  }, [theme]);
  const dark = theme ? theme === "dark" : window.matchMedia?.("(prefers-color-scheme: dark)").matches;
  return (
    <button className="ghost theme-toggle" onClick={() => setTheme(dark ? "light" : "dark")} aria-label="Toggle dark mode">
      {dark ? "☀ Day edition" : "☾ Night edition"}
    </button>
  );
}

function MarketClock() {
  const health = useQuery({ queryKey: ["data-health"], queryFn: () => unwrap(api.GET("/api/data/health")) });
  const eq = health.data?.datasets.find((d) => d.dataset === "equities");
  const job = health.data?.jobs[0];
  const kind = job?.status === "ok" ? "ok" : job?.status === "error" ? "err" : "warn";
  return (
    <div className="market-clock">
      <div>Prices to <b>{health.isLoading ? "…" : eq?.last ? shortDate(eq.last) : "–"}</b></div>
      <div><i className={`dot ${job ? kind : ""}`} />Daily job <b>{health.isLoading ? "checking…" : job ? `${job.status} · ${job.run_date.slice(5)}` : "not run"}</b></div>
    </div>
  );
}

export default function App() {
  return (
    <div className="shell">
      <aside className="rail">
        <Link to="/" className="wordmark" aria-label="AlphaEngine home">
          <span className="wordmark-title"><em>Alpha</em>Engine</span>
          <span className="wordmark-sub">NSE · after-tax ledger</span>
        </Link>
        <nav aria-label="Main">
          {NAV.map((n, i) => (
            <NavLink key={n.to} to={n.to} end={n.end}>
              <span className="idx">{String(i + 1).padStart(2, "0")}</span>
              {n.label}
            </NavLink>
          ))}
        </nav>
        <div className="rail-foot">
          <MarketClock />
          <ThemeToggle />
          <p className="disclaimer">Research &amp; paper trading. Not investment advice.</p>
        </div>
      </aside>
      <main>
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/portfolios/:name" element={<PortfolioPage />} />
          <Route path="/backtests" element={<BacktestsPage />} />
          <Route path="/backtests/:runId" element={<BacktestDetailPage />} />
          <Route path="/strategies" element={<StrategiesPage />} />
          <Route path="/journal" element={<JournalPage />} />
          <Route path="/goal" element={<GoalPage />} />
          <Route path="/data" element={<DataPage />} />
          <Route path="*" element={<Page title="Not found"><Empty>No page here. <Link to="/">Back to the overview</Link>.</Empty></Page>} />
        </Routes>
      </main>
    </div>
  );
}
