import type { ReactNode } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { SeriesPoint } from "../api/client";
import { pct, shortDate, tone } from "../format";

export function Page({
  title,
  eyebrow,
  lede,
  actions,
  children,
}: {
  title: string;
  eyebrow?: string;
  lede?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="page">
      <header className="page-head">
        <div>
          {eyebrow && <div className="eyebrow">{eyebrow}</div>}
          <h1 className="page-title">{title}</h1>
          {lede && <p className="lede">{lede}</p>}
        </div>
        {actions && <div className="actions">{actions}</div>}
      </header>
      {children}
    </section>
  );
}

export function Card({ title, children, extra }: { title?: string; children: ReactNode; extra?: ReactNode }) {
  return (
    <div className="card">
      {(title || extra) && (
        <div className="card-head">
          {title && <h2 className="card-title">{title}</h2>}
          {extra}
        </div>
      )}
      {children}
    </div>
  );
}

export function Kpi({ label, value, sub, tone: t }: { label: string; value: string; sub?: ReactNode; tone?: string }) {
  return (
    <div className="kpi">
      <span className="kpi-label">{label}</span>
      <b className={`kpi-value ${t ?? ""}`} title={value} style={{ fontWeight: 400 }}>{value}</b>
      {sub && <span className="kpi-sub">{sub}</span>}
    </div>
  );
}

/** Signed percentage with an up/down marker. */
export function Delta({ v, digits = 2 }: { v: number | null | undefined; digits?: number }) {
  return <span className={`delta ${tone(v)}`}>{pct(v, digits, true)}</span>;
}

export function Badge({ children, kind = "neutral" }: { children: ReactNode; kind?: string }) {
  return <span className={`badge badge-${kind}`}>{children}</span>;
}

export function Side({ side }: { side: string }) {
  const s = side.toUpperCase();
  return <span className={`side side-${s === "BUY" ? "buy" : s === "SELL" ? "sell" : "wait"}`}>{s}</span>;
}

export function Loading({ what = "Loading" }: { what?: string }) {
  return <p className="loading">{what}…</p>;
}

export function ErrorBox({ error }: { error: unknown }) {
  return <div className="error">{error instanceof Error ? error.message : String(error)}</div>;
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty">{children}</div>;
}

const COLORS = ["var(--series-a)", "var(--series-b)", "var(--series-c)", "var(--warn)"];

type TipPayload = { name?: string | number; value?: number | number[]; color?: string; stroke?: string };

function ChartTip({
  active,
  payload,
  label,
  format,
}: {
  active?: boolean;
  payload?: TipPayload[];
  label?: string;
  format: (v: number) => string;
}) {
  if (!active || !payload?.length) return null;
  return (
    <div className="chart-tip">
      <div className="tip-date">{label ? shortDate(String(label)) : ""}</div>
      {payload.map((p) => (
        <div className="tip-row" key={String(p.name)}>
          <span><i className="sw" style={{ background: p.stroke ?? p.color }} />{p.name}</span>
          <b>{Array.isArray(p.value) ? `${format(p.value[0])} – ${format(p.value[1])}` : format(Number(p.value))}</b>
        </div>
      ))}
    </div>
  );
}

const axis = { stroke: "var(--muted)", fontSize: 11, fontFamily: "var(--mono)", tickLine: false, axisLine: false } as const;

type Series = { name: string; data: SeriesPoint[]; color?: string };

/** Line chart for one or more date series aligned by date. */
export function SeriesChart({
  series,
  height = 280,
  format = (v: number) => v.toFixed(2),
  log = false,
  yearTicks = true,
  hideY = false,
}: {
  series: Series[];
  height?: number;
  format?: (v: number) => string;
  log?: boolean;
  yearTicks?: boolean;
  hideY?: boolean;
}) {
  const byDate = new Map<string, Record<string, number | string>>();
  for (const s of series) {
    for (const p of s.data) {
      const row = byDate.get(p.date) ?? { date: p.date };
      row[s.name] = p.value;
      byDate.set(p.date, row);
    }
  }
  const rows = [...byDate.values()].sort((a, b) => String(a.date).localeCompare(String(b.date)));
  return (
    <>
      {series.length > 1 && (
        <div className="legend">
          {series.map((s, i) => (
            <span key={s.name}><i style={{ background: s.color ?? COLORS[i % COLORS.length] }} />{s.name}</span>
          ))}
        </div>
      )}
      <div style={{ width: "100%", height }}>
        <ResponsiveContainer>
          <LineChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
            <CartesianGrid stroke="var(--line)" strokeDasharray="2 4" vertical={false} />
            <XAxis dataKey="date" minTickGap={48} {...axis}
                   tickFormatter={(d: string) => (yearTicks ? d.slice(0, 4) : shortDate(d).slice(0, 6))} />
            <YAxis hide={hideY} scale={log ? "log" : "auto"} domain={["auto", "auto"]} tickFormatter={format} width={70} allowDataOverflow {...axis} />
            <Tooltip content={<ChartTip format={format} />} cursor={{ stroke: "var(--line-strong)" }} />
            {series.map((s, i) => (
              <Line key={s.name} dataKey={s.name} dot={false} strokeWidth={i === 0 ? 2.2 : 1.6}
                    stroke={s.color ?? COLORS[i % COLORS.length]} isAnimationActive={false} connectNulls />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </>
  );
}

export function DrawdownChart({ data, height = 170 }: { data: SeriesPoint[]; height?: number }) {
  const f = (v: number) => `${(v * 100).toFixed(1)}%`;
  return (
    <div style={{ width: "100%", height }}>
      <ResponsiveContainer>
        <AreaChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
          <defs>
            <linearGradient id="ddfill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="var(--neg)" stopOpacity={0.05} />
              <stop offset="100%" stopColor="var(--neg)" stopOpacity={0.35} />
            </linearGradient>
          </defs>
          <CartesianGrid stroke="var(--line)" strokeDasharray="2 4" vertical={false} />
          <XAxis dataKey="date" tickFormatter={(d: string) => d.slice(0, 4)} minTickGap={48} {...axis} />
          <YAxis tickFormatter={(v: number) => `${Math.round(v * 100)}%`} width={70} {...axis} />
          <Tooltip content={<ChartTip format={f} />} cursor={{ stroke: "var(--line-strong)" }} />
          <Area dataKey="value" name="drawdown" stroke="var(--neg)" strokeWidth={1.2} fill="url(#ddfill)" isAnimationActive={false} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

/** Tiny trend line for tiles. Shows a flat rule until there are two points. */
export function Sparkline({ data, height = 46 }: { data: SeriesPoint[]; height?: number }) {
  const up = data.length > 1 ? data[data.length - 1].value >= data[0].value : true;
  const color = data.length > 1 ? (up ? "var(--pos)" : "var(--neg)") : "var(--line-strong)";
  const rows = data.length > 1 ? data : [{ date: "a", value: 1 }, { date: "b", value: 1 }];
  return (
    <div style={{ width: "100%", height }} aria-hidden>
      <ResponsiveContainer>
        <AreaChart data={rows} margin={{ top: 4, right: 0, bottom: 0, left: 0 }}>
          <defs>
            <linearGradient id={`sp-${up ? "u" : "d"}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={color} stopOpacity={0.25} />
              <stop offset="100%" stopColor={color} stopOpacity={0} />
            </linearGradient>
          </defs>
          <YAxis hide domain={["dataMin", "dataMax"]} />
          <Area dataKey="value" stroke={color} strokeWidth={1.6} fill={`url(#sp-${up ? "u" : "d"})`} isAnimationActive={false} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

/** Inline horizontal bar for weights (0..max). */
export function WeightBar({ v, max = 0.1 }: { v: number; max?: number }) {
  return (
    <span className="wbar">
      {pct(v)}
      <i style={{ width: `${Math.max(2, Math.min(1, v / max) * 56)}px` }} />
    </span>
  );
}
