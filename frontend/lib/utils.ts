/** Join truthy class names. Avoids adding clsx/tailwind-merge (no new deps). */
export function cn(...parts: Array<string | false | null | undefined>): string {
  return parts.filter(Boolean).join(" ");
}

/** Format a USD amount or a budget range for display; null → "—". */
export function formatBudget(
  min: string | number | null | undefined,
  max: string | number | null | undefined,
  currency = "USD",
): string {
  const n = (v: string | number | null | undefined) =>
    v === null || v === undefined ? null : Number(v);
  const lo = n(min);
  const hi = n(max);
  const sym = currency === "USD" ? "$" : `${currency} `;
  const fmt = (x: number) => `${sym}${x.toLocaleString()}`;
  if (lo === null && hi === null) return "—";
  if (lo !== null && hi !== null) {
    return lo === hi ? fmt(lo) : `${fmt(lo)} – ${fmt(hi)}`;
  }
  return fmt((lo ?? hi) as number);
}

/** Relative "time ago" from an ISO timestamp. */
export function timeAgo(iso: string | null | undefined): string {
  if (!iso) return "";
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return "";
  const secs = Math.max(0, Math.floor((Date.now() - then) / 1000));
  const units: Array<[number, string]> = [
    [60, "s"],
    [60, "m"],
    [24, "h"],
    [7, "d"],
    [4.345, "w"],
    [12, "mo"],
    [Number.POSITIVE_INFINITY, "y"],
  ];
  let value = secs;
  let unit = "s";
  for (const [div, label] of units) {
    if (value < div) {
      unit = label;
      break;
    }
    value = Math.floor(value / div);
    unit = label;
  }
  return value <= 0 ? "just now" : `${value}${unit} ago`;
}

/** Score band for color coding (03_UI_Spec §5.3). */
export function scoreBand(score: number): "low" | "mid" | "high" {
  if (score < 50) return "low";
  if (score < 70) return "mid";
  return "high";
}
