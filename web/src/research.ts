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
  maxDrawdown: number;
  turnover?: number; // per year
  verdict: string;
}

export const NIFTY_AFTER_TAX = 0.123;
export const RESEARCH_PERIOD = "Jan 2012 – Nov 2026";

export const FINDINGS: Record<string, Finding> = {
  low_vol_momentum: {
    role: "Stock satellite · quarterly",
    grade: "use",
    how: "From the 200 most liquid stocks, score each on 12-month momentum (skipping the last month) and low volatility. Hold the top 25, keep a stock until it falls out of the top 50, size steadier names larger, cap any one at 8% and any sector at 30%.",
    afterTax: 0.175,
    maxDrawdown: -0.323,
    turnover: 1.03,
    verdict: "Best and most robust: 4% chance the result is overfitted (PBO) and a strong walk-forward out-of-sample Sharpe of 1.18. This is the one being paper-traded.",
  },
  momentum_top20: {
    role: "Stock satellite · monthly",
    grade: "caution",
    how: "Top 20 of the 200 most liquid stocks by risk-adjusted 12-1 momentum, held until they drop out of the top 40. Halves equity exposure when Nifty is below its 200-day average.",
    afterTax: 0.154,
    maxDrawdown: -0.314,
    turnover: 2.18,
    verdict: "A real edge (19% before costs and tax), but monthly trading costs about 3% a year in charges and short-term tax, and results swing with the parameters (PBO 41%).",
  },
  fixed_mix: {
    role: "Core · quarterly",
    grade: "benchmark",
    how: "60% Nifty 50 ETF, 20% Nifty Next 50 ETF and 20% gold ETF, put back to those weights every quarter.",
    afterTax: 0.128,
    maxDrawdown: -0.285,
    turnover: 0.08,
    verdict: "Matches Nifty with a shallower worst fall, because gold zigs when stocks zag. A sensible low-effort core.",
  },
  buy_hold_nifty: {
    role: "Benchmark · buy once",
    grade: "benchmark",
    how: "Buy the Nifty 50 ETF (NIFTYBEES) once and never sell.",
    afterTax: 0.123,
    maxDrawdown: -0.363,
    turnover: 0.01,
    verdict: "The bar every strategy must clear after costs and tax. Zero effort; tax is paid only when you finally sell.",
  },
  core_satellite: {
    role: "Blend · monthly",
    grade: "avoid",
    how: "70% dual_momentum plus 30% momentum_top20, combined into one target each month.",
    afterTax: 0.089,
    maxDrawdown: -0.39,
    verdict: "Dragged down by its dual-momentum core. The idea is sound; rebuild it as fixed_mix core plus a low_vol_momentum satellite.",
  },
  dual_momentum: {
    role: "Trend allocation · monthly",
    grade: "avoid",
    how: "Hold whichever of Nifty 50, Next 50, Bank or Gold ETFs has the best 12-month return, or cash if none beats ~6.5% (T-bills).",
    afterTax: 0.062,
    maxDrawdown: -0.446,
    verdict: "Fails in India: it switches late and gets whipsawed. Only 9.3% even with no costs, and robustness testing raised 4 warnings.",
  },
  swing_breakout: {
    role: "Swing · daily",
    grade: "avoid",
    how: "Buy liquid stocks closing at a 52-week high while above their 200-day average (up to 10 at a time). Exit on a 3-ATR trailing stop, an 8% stop-loss or after 120 days.",
    afterTax: 0.039,
    maxDrawdown: -0.46,
    turnover: 3.13,
    verdict: "6.7% before costs and tax shrinks to 3.9%: frequent trades mean short-term tax at 20%. Research only.",
  },
  swing_pullback: {
    role: "Swing · daily",
    grade: "avoid",
    how: "Buy large stocks in an uptrend after a sharp 2-day dip (RSI(2) below 10). Sell on the bounce above the 5-day average, at a 10% loss or after 15 days.",
    afterTax: -0.047,
    maxDrawdown: -0.594,
    turnover: 33.65,
    verdict: "10,024 trades over 15 years: charges and slippage of ~₹9.9 L (nearly the whole starting capital) turn a 9.8% gross edge into a loss.",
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
