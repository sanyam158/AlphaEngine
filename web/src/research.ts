/**
 * Research findings for the built-in strategies: full-engine backtests 2012-01 → 2026-11,
 * ₹10 L start, Zerodha delivery costs, slippage and Indian capital-gains tax (docs/BACKTEST.md,
 * docs/ROBUSTNESS.md, docs/SWING_AND_PLANNING.md). Update when the research is re-run.
 */
export type Grade = "use" | "benchmark" | "caution" | "avoid";

export interface Finding {
  role: string;
  grade: Grade;
  how: string;
  afterTax: number; // after-tax annual return (XIRR, liquidated at the end)
  vs?: number; // benchmark for this row when it isn't the lump-sum Nifty figure (SIP rows)
  maxDrawdown: number;
  turnover?: number; // per year
  verdict: string;
}

export const NIFTY_AFTER_TAX = 0.124;
export const RESEARCH_PERIOD = "Jan 2012 – Nov 2026";

export const FINDINGS: Record<string, Finding> = {
  sip_trend_accumulator: {
    role: "Monthly SIP · stocks",
    grade: "use",
    how: "₹50k to start + ₹20k every month. Buy: a top-200 liquid stock above its 200-day average that ranks top 15 on momentum + low volatility. Sell: only when it closes 10% below its 200-day average. Up to 15 stocks, each filled to 1/15 of the portfolio, at most 4 per industry; winners are never trimmed.",
    afterTax: 0.184,
    vs: 0.115,
    maxDrawdown: -0.36,
    turnover: 0.44,
    verdict: "18.4% a year after tax vs 11.5% for the same SIP into Nifty (₹1.67 Cr vs ₹91 L from ₹36 L put in). It beat Nifty from every start year tested (2012, 2015, 2018, 2021). About 2 trades a month. Watch concentration: winners can grow to ~20%.",
  },
  low_vol_momentum: {
    role: "Stock satellite · quarterly",
    grade: "use",
    how: "From the 200 most liquid stocks, score each on 12-month momentum (skipping the last month) and low volatility. Hold the top 25, keep a stock until it falls out of the top 50, size steadier names larger, cap any one at 8% and any sector at 30%.",
    afterTax: 0.183,
    maxDrawdown: -0.32,
    turnover: 1.14,
    verdict: "Best and most robust: 4% chance the result is overfitted (PBO) and a strong walk-forward out-of-sample Sharpe of 1.18. This is the one being paper-traded.",
  },
  momentum_top20: {
    role: "Stock satellite · monthly",
    grade: "caution",
    how: "Top 20 of the 200 most liquid stocks by risk-adjusted 12-1 momentum, held until they drop out of the top 40. Halves equity exposure when Nifty is below its 200-day average.",
    afterTax: 0.154,
    maxDrawdown: -0.36,
    turnover: 2.30,
    verdict: "A real edge (19% before costs and tax), but monthly trading costs about 3% a year in charges and short-term tax, and results swing with the parameters (PBO 41%).",
  },
  fixed_mix: {
    role: "Core · quarterly",
    grade: "benchmark",
    how: "60% Nifty 50 ETF, 20% Nifty Next 50 ETF and 20% gold ETF, put back to those weights every quarter.",
    afterTax: 0.129,
    maxDrawdown: -0.28,
    turnover: 0.08,
    verdict: "Matches Nifty with a shallower worst fall, because gold zigs when stocks zag. A sensible low-effort core.",
  },
  buy_hold_nifty: {
    role: "Benchmark · buy once",
    grade: "benchmark",
    how: "Buy the Nifty 50 ETF (NIFTYBEES) once and never sell.",
    afterTax: 0.124,
    maxDrawdown: -0.36,
    turnover: 0.01,
    verdict: "The bar every strategy must clear after costs and tax. Zero effort; tax is paid only when you finally sell.",
  },
  core_satellite: {
    role: "Blend · monthly",
    grade: "avoid",
    how: "70% dual_momentum plus 30% momentum_top20, combined into one target each month.",
    afterTax: 0.087,
    maxDrawdown: -0.39,
    verdict: "Dragged down by its dual-momentum core. The idea is sound; rebuild it as fixed_mix core plus a low_vol_momentum satellite.",
  },
  dual_momentum: {
    role: "Trend allocation · monthly",
    grade: "avoid",
    how: "Hold whichever of Nifty 50, Next 50, Bank or Gold ETFs has the best 12-month return, or cash if none beats ~6.5% (T-bills).",
    afterTax: 0.056,
    maxDrawdown: -0.45,
    verdict: "Fails in India: it switches late and gets whipsawed. Only 9.3% even with no costs, and robustness testing raised 4 warnings.",
  },
  swing_breakout: {
    role: "Swing · daily",
    grade: "avoid",
    how: "Buy liquid stocks closing at a 52-week high while above their 200-day average (up to 10 at a time). Exit on a 3-ATR trailing stop, an 8% stop-loss or after 120 days.",
    afterTax: 0.111,
    maxDrawdown: -0.40,
    turnover: 5.98,
    verdict: "11.3% before tax, 11.1% after, still below Nifty with six times the trading and a −40% fall. Research only.",
  },
  swing_pullback: {
    role: "Swing · daily",
    grade: "avoid",
    how: "Buy large stocks in an uptrend after a sharp 2-day dip (RSI(2) below 10). Sell on the bounce above the 5-day average, at a 10% loss or after 15 days.",
    afterTax: -0.034,
    maxDrawdown: -0.58,
    turnover: 33.28,
    verdict: "9,978 trades over 15 years: about ₹10.7 L of charges and slippage (more than the starting capital) turn a gross edge into a loss.",
  },
};

export const GRADE_LABEL: Record<Grade, string> = {
  use: "Recommended",
  benchmark: "Benchmark / core",
  caution: "Works, with caveats",
  avoid: "Not worth running",
};

export const GRADE_COLOR: Record<Grade, string> = {
  use: "var(--pos)",
  benchmark: "var(--series-b)",
  caution: "var(--warn)",
  avoid: "var(--neg)",
};

export const GRADE_BADGE: Record<Grade, string> = { use: "ok", benchmark: "neutral", caution: "warn", avoid: "err" };

export const ORDER: Grade[] = ["use", "caution", "benchmark", "avoid"];
