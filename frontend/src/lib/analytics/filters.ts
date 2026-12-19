// Page filters live in the URL (shareable views, print/export friendly). Pure functions:
// URL ⇄ state ⇄ API query string.
import { CHANNELS, CONTENTS, LANGUAGES, PERIODS, SENTIMENTS, TABS, ZONES, type PeriodKey, type TabKey } from "./types";

export interface PageFilters {
  tab: TabKey;
  period: PeriodKey | "custom";
  start: string | null;        // YYYY-MM-DD, custom period only (inclusive)
  end: string | null;          // YYYY-MM-DD, inclusive
  compare: boolean;            // show N-1
  brand: string | null;
  sectors: string[];           // sectors of the chosen brand (their products and competitors); [] = all
  channels: string[];
  sentiments: string[];
  languages: string[];
  contents: string[];
  zones: string[];             // dz | unknown | foreign
  tags: string[];              // tag ids (the organization's own tags)
}

export type ListKey = "channels" | "sentiments" | "languages" | "contents" | "zones";
export const LIST_OPTIONS: Record<ListKey, readonly string[]> = {
  // positive, neutral, negative: the sentiments the charts show (product decision)
  channels: CHANNELS, sentiments: SENTIMENTS.slice(0, 3), languages: LANGUAGES, contents: CONTENTS,
  zones: ZONES,
};
// URL key and API key of each list filter
const LIST_PARAM: Record<ListKey, string> = {
  channels: "channel", sentiments: "sentiment", languages: "language", contents: "content",
  zones: "zone",
};

export const DEFAULTS: PageFilters = {
  tab: "executive", period: "30d", start: null, end: null, compare: true, brand: null, sectors: [],
  // Algeria first: the clients watch the Algerian market (unchecking every zone shows all).
  channels: [], sentiments: [], languages: [], contents: [], zones: ["dz"], tags: [],
};

const sameList = (a: string[], b: string[]) => a.length === b.length && a.every((x) => b.includes(x));
// URL value for "every zone" (an empty list would read as the default, Algeria).
const ALL = "all";

const DATE = /^\d{4}-\d{2}-\d{2}$/;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

interface ParamsLike { get(name: string): string | null; getAll(name: string): string[] }

export function parseFilters(sp: ParamsLike): PageFilters {
  const tab = sp.get("tab");
  const period = sp.get("period");
  const start = sp.get("start");
  const end = sp.get("end");
  const custom = period === "custom" && !!start && !!end && DATE.test(start) && DATE.test(end) && start <= end;
  const list = (k: ListKey) => {
    const allowed = LIST_OPTIONS[k];
    return Array.from(new Set(sp.getAll(LIST_PARAM[k]).filter((v) => allowed.includes(v))));
  };
  return {
    tab: (TABS as readonly string[]).includes(tab ?? "") ? (tab as TabKey) : DEFAULTS.tab,
    period: custom ? "custom" : (PERIODS as readonly string[]).includes(period ?? "") ? (period as PeriodKey) : DEFAULTS.period,
    start: custom ? start : null,
    end: custom ? end : null,
    compare: sp.get("compare") !== "0",
    brand: sp.get("brand") || null,
    sectors: sp.get("brand") ? Array.from(new Set(sp.getAll("sector").filter((v) => UUID.test(v)))).slice(0, 20) : [],
    channels: list("channels"), sentiments: list("sentiments"), languages: list("languages"), contents: list("contents"),
    zones: sp.getAll(LIST_PARAM.zones).includes(ALL) ? []
      : sp.getAll(LIST_PARAM.zones).length ? list("zones") : [...DEFAULTS.zones],
    tags: Array.from(new Set(sp.getAll("tag").filter((v) => UUID.test(v)))).slice(0, 20),
  };
}

/** URL query of the page (defaults left out, so a plain link stays short). */
export function toSearch(f: PageFilters): string {
  const p = new URLSearchParams();
  if (f.tab !== DEFAULTS.tab) p.set("tab", f.tab);
  if (f.period === "custom" && f.start && f.end) {
    p.set("period", "custom"); p.set("start", f.start); p.set("end", f.end);
  } else if (f.period !== DEFAULTS.period) p.set("period", f.period);
  if (!f.compare) p.set("compare", "0");
  if (f.brand) p.set("brand", f.brand);
  if (f.brand) for (const v of f.sectors) p.append("sector", v);
  for (const k of Object.keys(LIST_PARAM) as ListKey[]) {
    if (k === "zones" && sameList(f.zones, DEFAULTS.zones)) continue;
    if (k === "zones" && f.zones.length === 0) { p.set(LIST_PARAM.zones, ALL); continue; }
    for (const v of f[k]) p.append(LIST_PARAM[k], v);
  }
  for (const v of f.tags) p.append("tag", v);
  return p.toString();
}

/** The day after an inclusive YYYY-MM-DD end date (the API period end is exclusive). */
export function nextDay(d: string): string {
  const [y, m, day] = d.split("-").map(Number);
  const n = new Date(Date.UTC(y, m - 1, day + 1));
  return n.toISOString().slice(0, 10);
}

/** Query string for the API: the global filters only (the tab is in the path). Custom dates
 *  are local days of the analytics timezone; the server reads naive times in that zone. */
export function toApiQuery(f: PageFilters): URLSearchParams {
  const p = new URLSearchParams();
  if (f.period === "custom" && f.start && f.end) {
    p.set("start", `${f.start}T00:00:00`);
    p.set("end", `${nextDay(f.end)}T00:00:00`);
  } else {
    p.set("period", f.period === "custom" ? DEFAULTS.period : f.period);
  }
  if (f.brand) p.set("brand_id", f.brand);
  if (f.brand) for (const v of f.sectors) p.append("sector", v);
  for (const k of Object.keys(LIST_PARAM) as ListKey[]) for (const v of f[k]) p.append(LIST_PARAM[k], v);
  for (const v of f.tags) p.append("tag", v);
  return p;
}

export function activeCount(f: PageFilters): number {
  return f.channels.length + f.sentiments.length + f.languages.length + f.contents.length
    + (sameList(f.zones, DEFAULTS.zones) ? 0 : 1) + f.tags.length + (f.brand ? 1 : 0) + (f.sectors.length ? 1 : 0);
}

export function resetFilters(f: PageFilters): PageFilters {
  return { ...DEFAULTS, tab: f.tab };
}
