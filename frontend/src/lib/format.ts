// Number + date formatting used everywhere: compact USD on KPIs ($12.3K), full USD in tables, ISO → "Dec 4, 2026".
const USD_FULL = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", minimumFractionDigits: 2, maximumFractionDigits: 2 });
const USD_WHOLE = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });
const USD_COMPACT = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", notation: "compact", maximumFractionDigits: 1 });
const INT = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });
const DATE = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", year: "numeric" });
const DATE_TIME = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", year: "numeric", hour: "numeric", minute: "2-digit" });
const MONTH = new Intl.DateTimeFormat("en-US", { month: "short", year: "2-digit" });

const finite = (n: unknown): n is number => typeof n === "number" && Number.isFinite(n);

/** Full USD for tables: $12,345.67 */
export function usd(n: number | null | undefined): string {
  return finite(n) ? USD_FULL.format(n) : "—";
}

/** Whole-dollar USD: $12,346 */
export function usdWhole(n: number | null | undefined): string {
  return finite(n) ? USD_WHOLE.format(n) : "—";
}

/** Compact USD for KPIs and chart axes: $12.3K, $1.2M (values under $1,000 stay whole dollars). */
export function usdCompact(n: number | null | undefined): string {
  if (!finite(n)) return "—";
  return Math.abs(n) < 1000 ? USD_WHOLE.format(n) : USD_COMPACT.format(n);
}

export function int(n: number | null | undefined): string {
  return finite(n) ? INT.format(n) : "—";
}

/** A percentage given in points (0–100): 12.345 → "12.3%". */
export function pct(n: number | null | undefined, digits = 1): string {
  return finite(n) ? `${n.toFixed(digits).replace(/\.0+$/, "")}%` : "—";
}

/** Date-only strings ("2026-12-04") are calendar dates: parse them as local midnight so no timezone shifts the day. */
export function parseIso(s: string | null | undefined): Date | null {
  if (!s) return null;
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s.trim());
  const d = m ? new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3])) : new Date(s);
  return Number.isNaN(d.getTime()) ? null : d;
}

/** ISO → "Dec 4, 2026" */
export function date(s: string | null | undefined): string {
  const d = parseIso(s);
  return d ? DATE.format(d) : s ? String(s) : "—";
}

/** ISO timestamp → "Dec 4, 2026, 3:05 PM" */
export function dateTime(s: string | null | undefined): string {
  const d = parseIso(s);
  if (!d) return s ? String(s) : "—";
  return /^\d{4}-\d{2}-\d{2}$/.test(String(s).trim()) ? DATE.format(d) : DATE_TIME.format(d);
}

/** "2026-07" → "Jul 26" */
export function month(s: string): string {
  const m = /^(\d{4})-(\d{2})/.exec(s);
  return m ? MONTH.format(new Date(Number(m[1]), Number(m[2]) - 1, 1)) : s;
}

export function duration(seconds: number | null | undefined): string {
  if (!finite(seconds)) return "—";
  if (seconds < 60) return `${Math.round(seconds)}s`;
  const m = Math.floor(seconds / 60);
  const s = Math.round(seconds % 60);
  return m < 60 ? `${m}m ${s}s` : `${Math.floor(m / 60)}h ${m % 60}m`;
}

export function titleCase(s: string): string {
  return s.toLowerCase().replace(/[_-]+/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}
