# AlphaEngine: user guide

AlphaEngine is your personal investing dashboard for Indian stocks (NSE). It suggests what to buy
and sell, tests strategies on 15 years of history, and keeps practice (paper) portfolios.
**It never places real orders.** You decide, and you place real trades in your broker app
yourself.

---

## 1. Start the website

Open **PowerShell** and run these two commands:

```powershell
cd C:\Users\sanya\Desktop\repos\AlphaEngine
```

```powershell
.venv\Scripts\alphaengine.exe serve
```

Wait about 15 seconds, until you see `Uvicorn running on http://127.0.0.1:8000`, then open
**http://127.0.0.1:8000** in your browser.

- **Keep that PowerShell window open.** Closing it, or pressing `Ctrl + C` in it, stops the website.
- The website runs only on your computer. Nobody else can reach it.
- Your portfolios and data are kept when you stop it. Starting it again picks up where you left off.

### Something went wrong?

| Problem | Fix |
|---|---|
| "Address already in use" / port 8000 busy | It's already running. Just open http://127.0.0.1:8000. Or use another port: `.venv\Scripts\alphaengine.exe serve --port 8001` |
| The page looks old after an update | Press `Ctrl + Shift + R` in the browser to reload it fresh |
| The page is blank or shows "Not found" | Rebuild the website once (see section 6), then start it again |
| Numbers look a day old | That's normal before 19:45 on a trading day; the daily update hasn't run yet (see section 3) |

---

## 2. The pages

The menu on the left has six pages. The moon/sun button switches between dark and light mode.

### Overview (home page)
- The total value of all your portfolios at the last market close.
- How each portfolio did today and since it started.
- **"The race"**: a chart of all portfolios side by side, each starting at 100.
- When the data was last updated, and whether last night's daily update worked.
- **New portfolio**: create a portfolio here (see section 4).
- Click a portfolio's name to open it.

### A portfolio's page
- The value over time, the holdings with profit and loss, and how many shares count as
  long-term for tax (held over a year).
- **Open orders**: what the system wants to buy or sell next.
- **Preview rebalance**: shows today's trade list, without placing anything.
- **Capital-gains estimate**: tax so far this financial year.
- For **manual** portfolios (your real money), you record each trade you placed at your
  broker here.
- **Pause / Resume** is the off switch. A paused portfolio stops producing new orders.

### Strategies
- A field guide to every strategy: what it does, its result after tax, its worst fall,
  and a verdict (*Recommended*, *Benchmark*, *Works with caveats*, *Not worth running*).
- Click a strategy to see **"If you started today"**: the stocks it would hold right now and why.
- **Recommended:** `sip_trend_accumulator` (for monthly SIP investing) and `low_vol_momentum`
  (for a lump sum).

### Backtest lab
- Test a strategy on past data: pick a strategy, a start date, a starting amount and
  optionally a monthly SIP, then press **Run**. It takes a minute or two.
- Results include charges, slippage and capital-gains tax, so they are realistic.
- Click any past run to see its growth chart, its worst falls, and year-by-year returns.

### Goal planner
- Enter a target amount, a number of years and your monthly SIP, then press **Simulate**.
- It runs thousands of possible futures and shows your chance of reaching the goal,
  after inflation and tax, plus the SIP that would make it likely.

### Journal
- A diary for your decisions: why you bought, sold or skipped something.
- Writing these down is the fastest way to learn from your own investing.

### Data health
- Where the prices come from (NSE's official daily files), and whether the latest checks passed.
- A history of the daily update runs. If something looks wrong on other pages, look here first.

---

## 3. The daily update (runs automatically)

Every weekday evening, Windows Task Scheduler runs the daily update by itself:

- **19:45**: the main run.
- **21:30**: a retry, in case the first one failed or the PC was off.

It downloads that day's closing prices, checks them, adds your monthly SIP money on the
first trading day of the month, works out new orders, fills paper orders, and values every
portfolio.

**The website doesn't need to be running for this.** But the PC must be on and you must be
logged in.

To run it by hand (for example, if your PC was off all evening):

```powershell
cd C:\Users\sanya\Desktop\repos\AlphaEngine
```

```powershell
scripts\run_eod.cmd
```

Its log is in `var\eod.log`. Running it twice is safe, because it skips work that's already done.

---

## 4. Portfolios: practice vs real money

There are two kinds of portfolio:

| Kind | What happens |
|---|---|
| **Paper** (practice) | The system "buys" and "sells" with pretend money at the real next-morning prices. Use it to watch a strategy for a few months before trusting it. |
| **Manual** (real money) | The system lists the trades to make. You place them in Zerodha or another broker, then record what you actually got. |

You can create a portfolio on the Overview page, or from PowerShell (run these inside the
AlphaEngine folder):

**Paper portfolio** with the recommended SIP strategy: ₹50,000 to start, plus ₹20,000 every month.
```powershell
.venv\Scripts\alphaengine.exe portfolio create sip_paper --strategy sip_trend_accumulator --capital 50000 --sip 20000
```

**Real-money portfolio** with the same strategy, where you place the orders yourself:
```powershell
.venv\Scripts\alphaengine.exe portfolio create sip_real --strategy sip_trend_accumulator --capital 50000 --sip 20000 --broker manual
```

### Monthly routine for a real-money portfolio
1. After the daily update on the first trading day of the month, open the portfolio's page
   or run the checklist command (below) to see this month's buys and sells.
2. Place those orders in your broker app the next morning.
3. Record each fill on the portfolio page. Or use this command, with the order number from
   the list and the quantity and price you actually got:
   ```powershell
   .venv\Scripts\alphaengine.exe portfolio fill 12 --qty 10 --price 1520.50
   ```
4. Now and then, compare the system with your broker. Download your holdings from the broker
   as CSV, then run:
   ```powershell
   .venv\Scripts\alphaengine.exe portfolio reconcile sip_real holdings.csv
   ```

---

## 5. Useful commands

Run these in PowerShell from the AlphaEngine folder
(`cd C:\Users\sanya\Desktop\repos\AlphaEngine` first).

| What you want | Command |
|---|---|
| Start the website | `.venv\Scripts\alphaengine.exe serve` |
| List all portfolios | `.venv\Scripts\alphaengine.exe portfolio list` |
| See one portfolio (holdings, P&L, orders) | `.venv\Scripts\alphaengine.exe portfolio show lowvol_paper` |
| Get this month's trade list as a CSV | `.venv\Scripts\alphaengine.exe portfolio checklist sip_real` |
| Add extra money to a portfolio | `.venv\Scripts\alphaengine.exe portfolio deposit sip_real 10000` |
| Change the monthly SIP amount | `.venv\Scripts\alphaengine.exe portfolio sip sip_real 25000` |
| Tax estimate per financial year | `.venv\Scripts\alphaengine.exe portfolio tax sip_real` |
| Ideas to save tax before 31 March | `.venv\Scripts\alphaengine.exe portfolio harvest sip_real` |
| Pause a portfolio (stop new orders) | `.venv\Scripts\alphaengine.exe portfolio pause sip_real` |
| Resume a paused portfolio | `.venv\Scripts\alphaengine.exe portfolio resume sip_real` |
| Run the daily update now | `scripts\run_eod.cmd` |
| Show help for any command | add `--help`, e.g. `.venv\Scripts\alphaengine.exe portfolio --help` |

**Your portfolios today:**
- `lowvol_paper`: practice, running `low_vol_momentum` with ₹10 L.
- `nifty_paper`: practice, buy-and-hold Nifty with ₹10 L, as the yardstick.

---

## 6. Rarely needed

**Rebuild the website.** Do this only after the website's code has been changed, or if the
page is blank. It needs Node.js installed.
```powershell
cd C:\Users\sanya\Desktop\repos\AlphaEngine\web
```
```powershell
npm install; npm run build
```

**Back up your data.** Everything lives in two places inside the AlphaEngine folder:
`alphaengine.db` (your portfolios, trades and backtests) and the `var` folder (price history).
Copy both somewhere safe now and then. Neither is saved to GitHub.

**Check the setup is healthy** (only needed after code changes):
```powershell
.venv\Scripts\pytest.exe -m "not integration" -q
```

---

## 7. Good habits before using real money

- **Paper-trade first** for at least 3–6 months, and compare against `nifty_paper`.
- **Expect bad years.** Even the best strategy here lost money in some years while Nifty
  went up, and fell about 36% in the 2020 crash. Stick to the rules through them, or don't start.
- **Watch concentration.** If one stock grows beyond about 20% of a portfolio, consider trimming it.
- **Keep the journal.** Write down why you deviated from the system, if you ever do.
- Past results don't guarantee future returns. This is a tool to help you decide, not
  investment advice.

More detail, if you're curious: `docs\SIP_STRATEGY.md` (the SIP strategy) and
`docs\PAPER_TRADING.md` (how portfolios and the daily update work).
