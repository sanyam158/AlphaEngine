# SIP strategy: `sip_trend_accumulator`

A recurring-investment way to own stocks: start with a lump sum, add money every month, buy
only steady uptrends, and sell only when a trend has clearly broken.

## The rules
On the **first trading day of each month**, the day new money arrives, signals use that day's
close and trades happen at the next day's open.

| Rule | What it says | Why |
|---|---|---|
| **Buy indicator** | The stock is one of the 200 most liquid on NSE, trades **above its 200-day average**, and ranks in the **top 15** by 12-month momentum (skipping the latest month) + low volatility | Steady winners keep winning more often than not. This is the most robust signal in the research (PBO 4%). |
| **Sell indicator** | The close is **10% or more below its 200-day average** | The long-term trend has clearly broken. The 10% margin avoids selling on wobbles around the average, which would mean charges plus 20% short-term tax every time. |
| **Position size** | Up to **15 stocks**, each filled to at most **1/15 (~6.7%)** of the portfolio; at most **4 per industry** | 15 names is diversified enough while staying manageable. The industry cap stops it becoming a single sector bet. |
| **New money** | Goes to the best-ranked buy signals, filling each one's slot in turn | Rupee-cost averaging into the strongest names. |
| **Winners** | **Never trimmed** | They keep compounding and become long-term (12.5% tax instead of 20%). |

Config: `alphaengine/strategy/builtin/sip_trend_accumulator.yaml` (`accumulate:` section).

## Backtest: ₹50,000 to start + ₹20,000 every month, Jan 2012 – Nov 2026
Zerodha delivery charges, slippage, STT, stamp duty, DP charges and capital-gains tax are paid
along the way; "after tax" also sells everything at the end and pays the exit tax. Money
put in: ₹36.1 L.

| Strategy (same SIP) | Return/yr (XIRR) | **After tax** | Worst fall | Ends with (after tax) | Trades |
|---|---|---|---|---|---|
| **sip_trend_accumulator** | 19.3% | **18.4%** | −36% | **₹1.67 Cr** | 507 |
| same, sell when 12-month momentum < 0 | 24.7% | 23.9% | −37% | ₹2.72 Cr | 592 |
| same, sell when the price crosses below the 200-day average | 22.2% | 21.5% | −41% | ₹2.20 Cr | 945 |
| low_vol_momentum (quarterly) | 16.3% | 16.2% | −32% | ₹1.37 Cr | 2,077 |
| fixed_mix (60/20/20 ETFs) | 13.2% | 12.5% | −28% | ₹99.5 L | 719 |
| Nifty 50 ETF | 12.3% | 11.5% | −36% | ₹91.3 L | 191 |

**It wins in every start year tested** (money-weighted, after tax):

| Start | sip_trend_accumulator | Nifty SIP | Money put in |
|---|---|---|---|
| Jan 2012 | 18.4% | 11.5% | ₹36.1 L |
| Jan 2015 | 18.3% | 11.1% | ₹28.9 L |
| Jan 2018 | 18.9% | 10.9% | ₹21.7 L |
| Jan 2021 | 23.5% | 8.8% | ₹14.5 L |

What to expect:
- About **2 trades a month**. Holdings average 16 months, and 59% of sales are taxed as long-term.
- **Bad years happen.** It lost 4–5% in 2018, 2022 and 2025 while Nifty gained, and fell 36%
  in the March 2020 crash (back to its peak by September 2020).
- **Winners get big.** No trimming means a strong stock can grow far beyond its slot: today
  CUPID is ~19% of the portfolio. That's the source of the returns, and also the main risk.
  Consider trimming any single stock above ~20% if that concentration worries you.

**About the variants.** The 10%-below-the-average sell rule was chosen before looking at any
results. Two alternatives were tested at the same time and both did better here (21.5% and 23.9%).
Picking the best of three after seeing the results overstates what you'll get in the future,
which is why the built-in keeps the rule chosen up front. All three beat Nifty by 7–12 points a
year. A sensible way to use this: paper-trade the built-in alongside the momentum-sell variant
for a few months.

## Every strategy on the same SIP (Nov 2026 comparison)
₹50,000 to start + ₹20,000 a month, Jan 2012 – Nov 2026 (₹36.1 L put in). New strategies
(marked *new*) had their rules fixed before any results were seen. "Beat Nifty" is the share of
rolling windows in which the strategy grew faster than the same SIP into a Nifty 50 ETF.

| Strategy | After tax | Worst fall | Beat Nifty: 3 y / 5 y windows | Trades | From 2015 / 2018 |
|---|---|---|---|---|---|
| sip_sell_momentum (variant) | 23.9% | −37% | 100% / 100% | 592 | 21.7% / 24.2% |
| sip_sell_sma_cross (variant) | 21.5% | −41% | 76% / 79% | 945 | – |
| high52_accumulator *new* | 20.4% | −40% | 88% / 88% | 435 | 20.2% / 22.4% |
| sip_trend_25 *new* | 19.3% | −36% | 96% / 99% | 844 | 18.9% / 19.8% |
| momentum30 *new* | 18.5%¹ | −39% | 92% / 100% | 2,383 | 18.0% / 18.6% |
| sip_trend_accumulator | 18.4% | −36% | 87% / 87% | 507 | 18.3% / 18.9% |
| low_vol_momentum | 16.1% | −32% | 94% / 100% | 2,077 | – |
| momentum_top20 | 15.6% | −36% | 74% / 80% | 5,369 | – |
| global_mix *new* (ETFs incl. Nasdaq 100) | 14.1% | −28% | 71% / 85% | 963 | – |
| core_satellite_v2 *new* (60% fixed_mix + 40% low_vol_momentum) | 13.8% | −30% | 88% / 96% | 2,249 | – |
| fixed_mix | 12.5% | −28% | 48% / 40% | 719 | – |
| lowvol_momentum_regime *new* (halve stocks when Nifty < 200-day avg) | 12.5% | −32% | 66% / 54% | 1,981 | – |
| low_vol30 *new* | 12.3% | −30% | 72% / 47% | 1,720 | – |
| etf_trend *new* (ETFs only while above 200-day avg) | 11.8% | **−12%** | 42% / 19% | 614 | – |
| buy_hold_nifty | 11.5% | −36% | – | 191 | 11.0% / 10.7% |
| swing_breakout | 10.4% | −40% | 49% / 35% | 1,890 | – |
| core_satellite | 9.0% | −39% | 22% / 10% | 3,575 | – |
| dual_momentum | 6.0% | −46% | 18% / 8% | 422 | – |
| swing_pullback | −4.5% | −58% | 0% / 0% | 9,989 | – |

¹ Understated: it held Vedanta through its April 2026 demerger, which the engine books as a ~60%
loss (≈ ₹3.5 L) because demergers aren't modelled.

What the comparison says:
- **Trend-following accumulators win.** Every top strategy buys uptrend stocks with SIP money and
  holds winners. They're variations of one idea, not five independent ones.
- **Crash protection cost more than it saved.** The regime filter (12.5%) and ETF trend-following
  (11.8%, though only a −12% worst fall) gave up far more in rallies than they saved in falls,
  and the trend exits create short-term gains taxed at slab rate.
- **Adding Nasdaq 100 improved the ETF mix** (global_mix 14.1% vs fixed_mix 12.5%), with no losing
  calendar year since 2012.
- **Pure low volatility** (low_vol30) only matched Nifty: low volatility helps as a tie-breaker
  with momentum, not on its own.

The independent audit re-derived high52_accumulator, sip_trend_25, momentum30 and global_mix:
charges, every day's value and every year's tax match the engine.

## Running it
```bash
alphaengine backtest run sip_trend_accumulator --capital 50000 --sip 20000
alphaengine portfolio create sip_paper --strategy sip_trend_accumulator --capital 50000 --sip 20000
alphaengine portfolio create sip_real  --strategy sip_trend_accumulator --capital 50000 --sip 20000 --broker manual
```
The daily job deposits the SIP on the first trading day, creates that month's orders (paper:
filled next morning; manual: your checklist), and keeps tax lots for your ITR.

## How the numbers were checked
Every run here was re-derived by an independent audit: charges, the day-by-day cash and
holdings ledger, and each financial year's capital-gains tax match the engine exactly. Big
moves in held stocks were all genuine (Adani Feb 2023, Axis Bank Mar 2020, REC Jun 2024).
See docs/PLAN.md section 6b for the bugs the audit found and fixed.

Past results don't guarantee future returns, and this isn't investment advice.
