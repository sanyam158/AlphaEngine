import { useMutation, useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api, unwrap } from "../api/client";
import { Badge, Card, ErrorBox, Loading, Page, WeightBar } from "../components/ui";
import { pct } from "../format";
import {
  FINDINGS,
  GRADE_BADGE,
  GRADE_COLOR,
  GRADE_LABEL,
  NIFTY_AFTER_TAX,
  ORDER,
  RESEARCH_PERIOD,
  type Finding,
} from "../research";

const SCALE_MIN = -0.06;
const SCALE_MAX = 0.2;
const pos = (v: number) => `${((Math.min(SCALE_MAX, Math.max(SCALE_MIN, v)) - SCALE_MIN) / (SCALE_MAX - SCALE_MIN)) * 100}%`;

export default function StrategiesPage() {
  const list = useQuery({ queryKey: ["strategies"], queryFn: () => unwrap(api.GET("/api/strategies")) });
  const [selected, setSelected] = useState<string>("low_vol_momentum");
  const rank = (name: string) => {
    const f = FINDINGS[name];
    return f ? ORDER.indexOf(f.grade) * 10 - f.afterTax : 99;
  };
  const sorted = [...(list.data ?? [])].sort((a, b) => rank(a.name) - rank(b.name));

  return (
    <Page
      eyebrow={`Strategies · tested ${RESEARCH_PERIOD}`}
      title="The field guide"
      lede={<>Every built-in strategy, backtested on 15 years of NSE data after Zerodha charges, slippage and capital-gains tax. The marker on each bar is Nifty buy-and-hold at {pct(NIFTY_AFTER_TAX)} a year. Pick one to see today's target and its rules.</>}
    >
      {list.isLoading && <Loading what="Loading strategies" />}
      {list.error && <ErrorBox error={list.error} />}
      <div className="guide">
        {sorted.map((s) => (
          <Sheet key={s.name} name={s.name} description={s.description} schedule={s.schedule}
                 finding={FINDINGS[s.name]} on={s.name === selected} onPick={() => setSelected(s.name)} />
        ))}
      </div>
      <h2 className="section-title">{selected}</h2>
      <div className="grid grid-2">
        <Signals name={selected} />
        <Editor name={selected} />
      </div>
    </Page>
  );
}

function Sheet({
  name, description, schedule, finding: f, on, onPick,
}: { name: string; description: string | null | undefined; schedule: string; finding?: Finding; on: boolean; onPick: () => void }) {
  return (
    <button type="button" className={`sheet ${on ? "on" : ""}`} onClick={onPick} aria-pressed={on}
            style={{ ["--rank" as string]: f ? GRADE_COLOR[f.grade] : undefined }}>
      <div className="sheet-top">
        <div>
          <div className="sheet-name">{name}</div>
          <div className="sheet-role">{f?.role ?? `${schedule} · untested`}</div>
        </div>
        {f ? <Badge kind={GRADE_BADGE[f.grade]}>{GRADE_LABEL[f.grade]}</Badge> : <Badge>your config</Badge>}
      </div>
      <p>{f?.how ?? description}</p>
      {f && (
        <>
          <div className="sheet-figs">
            <div><b className={f.afterTax >= (f.vs ?? NIFTY_AFTER_TAX) ? "pos" : f.afterTax < 0 ? "neg" : ""}>{pct(f.afterTax)}</b><small>{f.vs ? "after tax · SIP" : "after tax / yr"}</small></div>
            <div><b>{pct(f.maxDrawdown, 0)}</b><small>worst fall</small></div>
            <div><b>{f.turnover === undefined ? "–" : pct(f.turnover, 0)}</b><small>turnover / yr</small></div>
          </div>
          <div className="versus" title={`${pct(f.afterTax)} vs Nifty ${pct(f.vs ?? NIFTY_AFTER_TAX)}${f.vs ? " (same SIP)" : ""}`}>
            <i style={{ width: pos(f.afterTax), background: GRADE_COLOR[f.grade] }} />
            <em style={{ left: pos(f.vs ?? NIFTY_AFTER_TAX) }} />
          </div>
          <div className="verdict">{f.verdict}</div>
        </>
      )}
    </button>
  );
}

function Signals({ name }: { name: string }) {
  const q = useQuery({
    queryKey: ["signals", name],
    queryFn: () => unwrap(api.GET("/api/strategies/{name}/signals", { params: { path: { name } } })),
  });
  const maxW = Math.max(0.05, ...(q.data?.positions.map((p) => p.weight) ?? []));
  return (
    <Card title="If you started today" extra={q.data && <span className="muted small">signals at close {q.data.as_of}</span>}>
      {q.isLoading && <Loading what="Computing signals" />}
      {q.error && <ErrorBox error={q.error} />}
      {q.data && (
        <>
          {q.data.notes.length > 0 && <ul className="notes">{q.data.notes.map((n) => <li key={n}>{n}</li>)}</ul>}
          <div className="table-wrap" style={{ maxHeight: 440, overflowY: "auto" }}><table>
            <thead><tr><th>Symbol</th><th>Weight</th><th className="text">Why</th></tr></thead>
            <tbody>{q.data.positions.map((p) => (
              <tr key={p.symbol}><td className="ticker">{p.symbol}</td><td><WeightBar v={p.weight} max={maxW} /></td><td className="text muted small">{p.reasons.join("; ")}</td></tr>
            ))}</tbody>
          </table></div>
          <p className="footnote">Cash {pct(q.data.cash)}. This is the target portfolio, not a trade list: a portfolio following it trades only the difference.</p>
        </>
      )}
    </Card>
  );
}

function Editor({ name }: { name: string }) {
  const detail = useQuery({
    queryKey: ["strategy", name],
    queryFn: () => unwrap(api.GET("/api/strategies/{name}", { params: { path: { name } } })),
  });
  const [text, setText] = useState("");
  useEffect(() => { if (detail.data) setText(detail.data.yaml); }, [detail.data]);
  const validate = useMutation({
    mutationFn: () => unwrap(api.POST("/api/strategies/validate", { body: { text } })),
  });
  return (
    <Card title="The rules (YAML)"
          extra={<button onClick={() => validate.mutate()} disabled={validate.isPending}>Validate</button>}>
      <textarea rows={20} value={text} onChange={(e) => setText(e.target.value)} spellCheck={false} aria-label="strategy config" />
      {validate.data?.ok && <p className="pos small">Valid: {validate.data.name} (hash {validate.data.config_hash}). Save it as a YAML file and run it from the CLI or the Backtest lab.</p>}
      {validate.data && !validate.data.ok && <ErrorBox error={validate.data.error} />}
      {validate.error && <ErrorBox error={validate.error} />}
      <p className="footnote">Edit to experiment. Changes here aren't saved; they're checked so you can copy them into a file.</p>
    </Card>
  );
}
