import { useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api, unwrap, type SeriesPoint } from "../api/client";
import { Badge, Card, Delta, Empty, ErrorBox, Loading, Page, SeriesChart, Sparkline } from "../components/ui";
import { inr, longDate, nextRebalance, pct, shortDate, tone } from "../format";

export default function HomePage() {
  const portfolios = useQuery({ queryKey: ["portfolios"], queryFn: () => unwrap(api.GET("/api/portfolios")) });
  const health = useQuery({ queryKey: ["data-health"], queryFn: () => unwrap(api.GET("/api/data/health")) });
  const strategies = useQuery({ queryKey: ["strategies"], queryFn: () => unwrap(api.GET("/api/strategies")) });
  const details = useQueries({
    queries: (portfolios.data ?? []).map((p) => ({
      queryKey: ["portfolio", p.name],
      queryFn: () => unwrap(api.GET("/api/portfolios/{name}", { params: { path: { name: p.name } } })),
    })),
  });
  const [creating, setCreating] = useState(false);

  const list = portfolios.data ?? [];
  const equityOf = (name: string): SeriesPoint[] => {
    const d = details.find((q) => q.data && !Array.isArray(q.data) && q.data.name === name)?.data;
    return d && Array.isArray(d.equity) ? d.equity : [];
  };
  const scheduleOf = (strategy: string) => strategies.data?.find((s) => s.name === strategy)?.schedule;

  const total = list.reduce((a, p) => a + (p.value ?? p.cash), 0);
  const invested = list.reduce((a, p) => a + p.initial_capital, 0);
  const gain = total - invested;
  const dayGain = list.reduce((a, p) => {
    const v = p.value ?? p.cash;
    return a + (p.day_change ? v - v / (1 + p.day_change) : 0);
  }, 0);
  const eq = health.data?.datasets.find((d) => d.dataset === "equities");
  const lastJob = health.data?.jobs[0];
  const rebalances = list
    .filter((p) => p.active)
    .map((p) => ({ name: p.name, when: nextRebalance(scheduleOf(p.strategy)) }));

  // Every portfolio rebased to 100 at its own start, so different sizes compare fairly.
  const race = list
    .map((p) => {
      const e = equityOf(p.name);
      return { name: p.name, data: e.map((x) => ({ date: x.date, value: (100 * x.value) / p.initial_capital })) };
    })
    .filter((s) => s.data.length > 1);

  return (
    <Page
      eyebrow={`Overview · ${longDate()}`}
      title="Your ledger"
      lede="Every portfolio, valued at the last close. The system signals; you decide and place real orders yourself."
      actions={<button className={creating ? "" : "primary"} onClick={() => setCreating((c) => !c)}>{creating ? "Close" : "+ New portfolio"}</button>}
    >
      <section className="hero">
        <div className="hero-main">
          <span className="kpi-label">Tracked value · paper + manual</span>
          <div className="hero-figure figure">{inr(total)}</div>
          <div className="hero-meta">
            <span>
              <b className={tone(gain)}>{gain >= 0 ? "+" : "−"}{inr(Math.abs(gain))}</b>{" "}
              <span className="muted">({pct(invested ? gain / invested : 0, 2, true)}) since start</span>
            </span>
            <span>
              <b className={tone(dayGain)}>{dayGain >= 0 ? "+" : "−"}{inr(Math.abs(dayGain))}</b> <span className="muted">last session</span>
            </span>
          </div>
        </div>
        <div className="hero-side">
          <div className="stat-row"><span>Prices up to</span><span>{health.isLoading ? "…" : eq?.last ? shortDate(eq.last) : "–"}</span></div>
          <div className="stat-row"><span>Universe</span><span>{health.isLoading ? "…" : eq ? `${eq.symbols.toLocaleString("en-IN")} symbols` : "–"}</span></div>
          <div className="stat-row">
            <span>Daily job</span>
            <span>
              <i className={`dot ${lastJob?.status === "ok" ? "ok" : lastJob?.status === "error" ? "err" : "warn"}`} />
              {health.isLoading ? "checking…" : lastJob ? `${lastJob.status} · ${shortDate(lastJob.run_date)}` : "never run"}
            </span>
          </div>
          {rebalances.map((r) => (
            <div className="stat-row" key={r.name}><span>Rebalance by</span><span>{r.when} <span className="muted small">· {r.name}</span></span></div>
          ))}
        </div>
      </section>

      {creating && <CreatePortfolio onDone={() => setCreating(false)} />}

      {portfolios.isLoading && <Loading what="Loading portfolios" />}
      {portfolios.error && <ErrorBox error={portfolios.error} />}
      {list.length === 0 && !portfolios.isLoading && (
        <Empty>No portfolios yet. Create a paper portfolio to follow a strategy.</Empty>
      )}
      {list.length > 0 && (
        <div className="tiles">
          {list.map((p) => {
            const value = p.value ?? p.cash;
            const since = value / p.initial_capital - 1;
            return (
              <article className="tile" key={p.name}>
                <div className="tile-head">
                  <div>
                    <Link className="tile-name" to={`/portfolios/${encodeURIComponent(p.name)}`}>{p.name}</Link>
                    <div className="tile-strategy">{p.strategy}</div>
                  </div>
                  <span style={{ display: "flex", gap: 6 }}>
                    {!p.active && <Badge kind="warn">paused</Badge>}
                    <Badge kind={p.broker === "manual" ? "accent" : "neutral"}>{p.broker}</Badge>
                  </span>
                </div>
                <div className="tile-figures">
                  <span className="tile-value figure">{inr(value)}</span>
                  <span style={{ textAlign: "right" }}>
                    <div><Delta v={p.day_change} /> <span className="muted small">day</span></div>
                    <div><span className={`delta ${tone(since)}`}>{pct(since, 1, true)}</span> <span className="muted small">total</span></div>
                  </span>
                </div>
                <Sparkline data={equityOf(p.name)} />
                <div className="tile-foot">
                  <span>cash {inr(p.cash)}</span>
                  <span>updated <span>{p.last_processed ?? "–"}</span></span>
                </div>
              </article>
            );
          })}
        </div>
      )}

      {race.length > 0 && (
        <Card title="The race · each portfolio rebased to 100">
          <SeriesChart series={race} height={240} yearTicks={false} format={(v) => v.toFixed(1)} />
          <p className="footnote">
            Paper results start small and noisy. Judge a strategy against its benchmark over quarters and years, not days.
          </p>
        </Card>
      )}
    </Page>
  );
}

function CreatePortfolio({ onDone }: { onDone: () => void }) {
  const qc = useQueryClient();
  const strategies = useQuery({ queryKey: ["strategies"], queryFn: () => unwrap(api.GET("/api/strategies")) });
  const [form, setForm] = useState({ name: "", strategy: "low_vol_momentum", capital: 1000000, broker: "paper" as "paper" | "manual" });
  const create = useMutation({
    mutationFn: () => unwrap(api.POST("/api/portfolios", { body: { ...form, band: 0, min_trade_value: 2000 } })),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["portfolios"] });
      onDone();
    },
  });
  return (
    <Card title="New portfolio">
      <form className="form" onSubmit={(e) => { e.preventDefault(); create.mutate(); }}>
        <label>Name<input required pattern="[A-Za-z0-9_\-]{2,64}" placeholder="e.g. real_lowvol" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></label>
        <label>Strategy
          <select value={form.strategy} onChange={(e) => setForm({ ...form, strategy: e.target.value })}>
            {strategies.data?.map((s) => <option key={s.name} value={s.name}>{s.name}</option>)}
          </select>
        </label>
        <label>Capital (₹)<input type="number" min={1000} step={1000} value={form.capital} onChange={(e) => setForm({ ...form, capital: Number(e.target.value) })} /></label>
        <label>Execution
          <select value={form.broker} onChange={(e) => setForm({ ...form, broker: e.target.value as "paper" | "manual" })}>
            <option value="paper">paper (simulated fills)</option>
            <option value="manual">manual (I trade at my broker)</option>
          </select>
        </label>
        <button className="primary" disabled={create.isPending}>Create</button>
      </form>
      {create.error && <ErrorBox error={create.error} />}
      <p className="footnote">It rebalances at the next daily job, or use “Preview rebalance” on its page.</p>
    </Card>
  );
}
