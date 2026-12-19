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
  hashtag?: string;
  emoji?: string;
  tag?: string;          // tag id
  word?: string;
  wilaya?: string;       // "01"…"69"
  demand?: string;       // purchase, comparison, price, availability, point_of_sale, delivery, promotion
  entity?: string;
  entity_type?: "brand" | "product" | "competitor";
  source?: string;
  day?: string;          // YYYY-MM-DD in the analytics timezone
  hour?: number;         // 0-23
  weekday?: number;      // 1 = Monday … 7 = Sunday
  /** Not a point filter: the entity types the chart counted (the Competition tab compares the
   *  brand with its competitors), sent as the page-level `entity_type` parameter. */
  entity_types?: ("brand" | "product" | "competitor")[];
  /** Several values of one dimension (the API takes `d_<key>` more than once): the analysed
   *  mentions behind a net sentiment, the frictions of the one-page Sales report. */
  sentiments?: string[];
  intents?: string[];
  demands?: string[];
}

export type DrillKey = keyof Drilldown;
export const DRILL_KEYS: DrillKey[] = ["channel", "sentiment", "language", "content", "emotion", "topic",
  "intent", "hashtag", "emoji", "tag", "word", "wilaya", "demand", "entity", "entity_type", "source", "day", "hour", "weekday"];

/** API query parameters of a drill-down (`d_<key>`). */
export function drillQuery(d: Drilldown): URLSearchParams {
  const p = new URLSearchParams();
  for (const k of DRILL_KEYS) {
    const v = d[k];
    if (v !== undefined && v !== null && v !== "") p.set(`d_${k}`, String(v));
  }
  for (const e of d.entity_types ?? []) p.append("entity_type", e);
  for (const v of d.sentiments ?? []) p.append("d_sentiment", v);
  for (const v of d.intents ?? []) p.append("d_intent", v);
  for (const v of d.demands ?? []) p.append("d_demand", v);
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
export function timelineDrill(b: Pick<Bucket, "t">, granularity: "hour" | "day"): Drilldown {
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

// --- per chart (tab 2) ---------------------------------------------------------------------

/** #6 sentiment by channel: one channel's segment of one sentiment. */
export function channelSentimentDrill(channel: string, sentiment: string): Drilldown {
  return { channel, sentiment };
}

/** #7 sentiment over time: the bucket and the sentiment of the clicked area. */
export function timelineSentimentDrill(b: Pick<Bucket, "t">, granularity: "hour" | "day", sentiment: string): Drilldown {
  return { ...timelineDrill(b, granularity), sentiment };
}

/** #8 emotions, #9 intents. */
export function emotionDrill(key: string): Drilldown {
  return { emotion: key };
}
export function intentDrill(key: string): Drilldown {
  return { intent: key };
}

/** #10 Sankey: a node ("level:key") opens its level; a link opens both of its ends. */
export function sankeyDrill(item: { source?: string; target?: string; id?: string }): Drilldown | null {
  const one = (id: string | undefined): Drilldown => {
    if (!id) return {};
    const i = id.indexOf(":");
    const level = id.slice(0, i), key = id.slice(i + 1);
    return level === "channel" ? { channel: key } : level === "topic" ? { topic: key }
      : level === "sentiment" ? { sentiment: key } : {};
  };
  const d = item.source && item.target ? { ...one(item.source), ...one(item.target) } : one(item.id);
  return isEmpty(d) ? null : d;
}

// --- per chart (tab 3) ---------------------------------------------------------------------

const RIVALS: Drilldown["entity_types"] = ["brand", "competitor"];

/** #11 share of voice, #13 positioning matrix: one brand or competitor. */
export function entityDrill(entity: string): Drilldown {
  return { entity, entity_types: RIVALS };
}
/** #12 share of voice over time: an entity in one bucket. */
export function entityTimeDrill(entity: string, b: Pick<Bucket, "t">, granularity: "hour" | "day"): Drilldown {
  return { ...timelineDrill(b, granularity), entity, entity_types: RIVALS };
}
/** #14 sentiment by competitor. */
export function entitySentimentDrill(entity: string, sentiment: string): Drilldown {
  return { entity, sentiment, entity_types: RIVALS };
}
/** #15 topics compared. */
export function entityTopicDrill(entity: string, topic: string): Drilldown {
  return { entity, topic, entity_types: RIVALS };
}

// --- per chart (tab 4) ---------------------------------------------------------------------

/** #16 velocity: one hour (local day and hour). */
export function velocityDrill(p: Pick<Bucket, "t">): Drilldown {
  return timelineDrill(p, "hour");
}
/** #17 detractors: the negative mentions of one account or site. */
export function detractorDrill(source: string): Drilldown {
  return { source, sentiment: "negative" };
}
/** #18 live feed: all negative mentions of the period. */
export function negativeDrill(): Drilldown {
  return { sentiment: "negative" };
}

// --- per chart (tab 5) ---------------------------------------------------------------------

/** #20 topic treemap. */
export function topicDrill(topic: string): Drilldown {
  return { topic };
}
/** #21 word cloud: the mentions containing the word (split the same way as the cloud). */
export function wordDrill(word: string): Drilldown {
  return { word };
}
/** #22 top hashtags and emojis. */
export function hashtagDrill(hashtag: string): Drilldown {
  return { hashtag };
}
export function emojiDrill(emoji: string): Drilldown {
  return { emoji };
}
/** #23 heatmap: a weekday (1 = Monday) and an hour. */
export function heatDrill(weekday: number, hour: number): Drilldown {
  return { weekday, hour };
}
/** #24 top sources, #25 influencers: one account or site. */
export function sourceDrill(source: string): Drilldown {
  return { source };
}

// --- per chart (P9) ------------------------------------------------------------------------

/** Geography: the mentions naming a wilaya. */
export function wilayaDrill(code: string): Drilldown {
  return { wilaya: code };
}
