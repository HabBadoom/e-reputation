// Uniform drill-down contract: every clickable chart turns a click into a `Drilldown` with a
// pure `toDrilldown`-style function. The server combines it with the page filters
// (docs/analytics.md, "Chart → drill-down filter").
import type { Bucket, SentimentKey, Step } from "./types";

export interface Drilldown {
  channel?: string;
  sentiment?: string;
  language?: string;
  content?: string;
  emotion?: string;
  topic?: string;
  intent?: string;
  entity?: string;
  entity_type?: "brand" | "product" | "competitor";
  source?: string;
  day?: string;          // YYYY-MM-DD in the analytics timezone
  hour?: number;         // 0-23
  weekday?: number;      // 1 = Monday … 7 = Sunday
}

export type DrillKey = keyof Drilldown;
export const DRILL_KEYS: DrillKey[] = ["channel", "sentiment", "language", "content", "emotion", "topic",
  "intent", "entity", "entity_type", "source", "day", "hour", "weekday"];

/** API query parameters of a drill-down (`d_<key>`). */
export function drillQuery(d: Drilldown): URLSearchParams {
  const p = new URLSearchParams();
  for (const k of DRILL_KEYS) {
    const v = d[k];
    if (v !== undefined && v !== null && v !== "") p.set(`d_${k}`, String(v));
  }
  return p;
}

export function withoutKey(d: Drilldown, key: DrillKey): Drilldown {
  const copy = { ...d };
  delete copy[key];
  return copy;
}

export function isEmpty(d: Drilldown): boolean {
  return DRILL_KEYS.every((k) => d[k] === undefined);
}

// --- per chart (tab 1) ---------------------------------------------------------------------

/** #1 timeline: a daily bucket opens that day; an hourly bucket opens that day and hour.
 *  Bucket times carry the analytics timezone's offset, so their first characters are the
 *  local date and hour. */
export function timelineDrill(b: Bucket, granularity: "hour" | "day"): Drilldown {
  const day = b.t.slice(0, 10);
  return granularity === "hour" ? { day, hour: Number(b.t.slice(11, 13)) } : { day };
}

/** #3 sentiment donut. */
export function sentimentDrill(key: SentimentKey): Drilldown {
  return { sentiment: key };
}

/** #5 growth waterfall: a channel step opens that channel; the two totals open nothing more
 *  than the page filters (null = not clickable). */
export function growthDrill(s: Step): Drilldown | null {
  return s.key === "previous" || s.key === "current" ? null : { channel: s.key };
}
