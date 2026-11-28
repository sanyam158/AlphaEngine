/** Indian-style money: ₹12.3 L / ₹1.25 Cr above a lakh, grouped rupees below. */
export function inr(v: number | null | undefined, digits = 0): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "–";
  const a = Math.abs(v);
  const sign = v < 0 ? "−" : "";
  if (a >= 1e7) return `${sign}₹${(a / 1e7).toFixed(2)} Cr`;
  if (a >= 1e5) return `${sign}₹${(a / 1e5).toFixed(2)} L`;
  return `${sign}₹${a.toLocaleString("en-IN", { maximumFractionDigits: digits, minimumFractionDigits: digits })}`;
}

export function pct(v: number | null | undefined, digits = 1, signed = false): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "–";
  const s = (v * 100).toFixed(digits);
  return `${signed && v > 0 ? "+" : ""}${s.replace("-", "−")}%`;
}

export function num(v: number | null | undefined, digits = 2): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "–";
  return v.toFixed(digits);
}

export function tone(v: number | null | undefined): "pos" | "neg" | "" {
  if (v === null || v === undefined || !Number.isFinite(v) || v === 0) return "";
  return v > 0 ? "pos" : "neg";
}

export function shortDate(d: string): string {
  const dt = new Date(d);
  return dt.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" });
}

export function longDate(d: Date = new Date()): string {
  return d.toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short", year: "numeric" });
}

/**
 * Calendar end of the current rebalance period. Strategies rebalance on the last trading day of
 * each period, so the real date can be a day or two earlier (weekends, holidays).
 */
export function nextRebalance(schedule: string | undefined, today: Date = new Date()): string {
  const y = today.getFullYear();
  const m = today.getMonth();
  const end = (year: number, month: number) => new Date(year, month + 1, 0);
  let d: Date;
  switch (schedule) {
    case "daily":
      return "every trading day";
    case "weekly":
      d = new Date(today);
      d.setDate(today.getDate() + ((5 - today.getDay() + 7) % 7));
      break;
    case "monthly":
      d = end(y, m);
      break;
    case "quarterly":
      d = end(y, Math.floor(m / 3) * 3 + 2);
      break;
    case "yearly":
      d = end(y, 11);
      break;
    default:
      return "–";
  }
  return d.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
}
