import { useQuery } from "@tanstack/react-query";
import { useParams } from "react-router-dom";
import { api, unwrap } from "../api/client";
import { Card, DrawdownChart, ErrorBox, Kpi, Loading, Page, SeriesChart } from "../components/ui";
import { inr, num, pct, tone } from "../format";

type M = Record<string, unknown>;

/** Background tint by size of out/under-performance, capped at ±15 points. */
function heat(diff: number) {
  const a = Math.min(1, Math.abs(diff) / 0.15) * 22;
  const c = diff >= 0 ? "var(--pos)" : "var(--neg)";
  return { background: `color-mix(in srgb, ${c} ${a.toFixed(0)}%, transparent)`, color: diff ? c : undefined };
}
const n = (v: unknown) => (typeof v === "number" ? v : null);

export function MetricsTable({ metrics }: { metrics: M }) {
  const bm = (metrics.benchmark ?? {}) as M;
  const rows: [string, string][] = [
    ["CAGR (time-weighted)", pct(n(metrics.cagr))],
    ["XIRR / after-tax XIRR", `${pct(n(metrics.xirr))} / ${pct(n(metrics.after_tax_xirr))}`],
    ["Volatility", pct(n(metrics.volatility))],
    ["Sharpe / Sortino", `${num(n(metrics.sharpe))} / ${num(n(metrics.sortino))}`],
    ["Max drawdown", `${pct(n(metrics.max_drawdown))} (${metrics.peak ?? "?"} → ${metrics.trough ?? "?"})`],
    ["Beta / alpha", `${num(n(bm.beta))} / ${pct(n(bm.alpha))}`],
    ["Turnover / year", pct(n(metrics.turnover), 0)],
    ["Cost drag / tax drag", `${pct(n(metrics.cost_drag), 2)} / ${pct(n(metrics.tax_drag), 2)}`],
    ["Avg holding period", `${num(n(metrics.avg_holding_days), 0)} days`],
    ["Sales taxed long-term", pct(n(metrics.long_term_share), 0)],
    ["Final / after tax & exit", `${inr(n(metrics.final_value))} / ${inr(n(metrics.after_tax_value))}`],
  ];
  return (
    <table><tbody>{rows.map(([k, v]) => <tr key={k}><td className="muted">{k}</td><td>{v}</td></tr>)}</tbody></table>
  );
}

export default function BacktestDetailPage() {
  const { runId = "" } = useParams();
  const q = useQuery({
    queryKey: ["backtest", runId],
    queryFn: () => unwrap(api.GET("/api/backtests/{run_id}", { params: { path: { run_id: runId } } })),
  });
  if (q.isLoading) return <Loading what="Loading backtest" />;
  if (q.error || !q.data) return <Page eyebrow="Backtest" title="Run not found"><ErrorBox error={q.error ?? "not found"} /></Page>;
  const d = q.data;
  const m = d.metrics as M;
  const yr = (m.yearly_returns ?? {}) as Record<string, number>;
  const byr = (((m.benchmark ?? {}) as M).yearly_returns ?? {}) as Record<string, number>;
  return (
    <Page eyebrow={`Backtest · ${d.start} → ${d.end}`} title={d.strategy}
          lede={<span className="small">Run <code>{d.run_id}</code> · data <code>{d.data_snapshot}</code> · code <code>{d.git_sha?.slice(0, 7) ?? "?"}</code></span>}>
      <div className="kpis">
        <Kpi label="CAGR" value={pct(d.cagr)} sub={`benchmark ${pct(d.benchmark_cagr)}`} tone={tone((d.cagr ?? 0) - (d.benchmark_cagr ?? 0))} />
        <Kpi label="After-tax XIRR" value={pct(d.after_tax_xirr)} sub="if sold at the end" />
        <Kpi label="Max drawdown" value={pct(d.max_drawdown)} tone="neg" />
        <Kpi label="Sharpe" value={num(d.sharpe)} />
      </div>
      <Card title="Growth of ₹1 · log scale">
        <SeriesChart log series={[{ name: d.strategy, data: d.equity }, { name: "benchmark", data: d.benchmark }]} format={(v) => v.toFixed(2)} />
      </Card>
      <Card title="Drawdown · distance below the previous peak"><DrawdownChart data={d.drawdown} /></Card>
      <div className="grid grid-2">
        <Card title="Metrics"><MetricsTable metrics={m} /></Card>
        <Card title="Calendar years">
          <div className="table-wrap"><table>
            <thead><tr><th>Year</th><th>Strategy</th><th>Benchmark</th><th>Diff</th></tr></thead>
            <tbody>{Object.keys(yr).sort().map((y) => (
              <tr key={y}><td className="ticker">{y}</td><td className={`heat ${tone(yr[y])}`}>{pct(yr[y])}</td><td className="heat muted">{pct(byr[y])}</td>
                <td className="heat" style={heat(byr[y] === undefined ? 0 : yr[y] - byr[y])}>{byr[y] === undefined ? "–" : pct(yr[y] - byr[y], 1, true)}</td></tr>
            ))}</tbody>
          </table></div>
        </Card>
      </div>
      <Card title="Strategy config"><pre className="code">{JSON.stringify(d.strategy_config, null, 2)}</pre></Card>
    </Page>
  );
}
