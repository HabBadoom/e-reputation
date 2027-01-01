import type { Drilldown } from "./drilldown";
// Shapes of the Reporting & Analytics API (backend/app/modules/analytics/explore.py,
// docs/analytics.md). Kept apart from lib/api.ts: this module grows tab by tab.
import type { Mention } from "@/lib/api";

export const CHANNELS = ["facebook", "instagram", "tiktok", "youtube", "linkedin", "reddit", "x", "web", "rss"] as const;
export type Channel = (typeof CHANNELS)[number] | "social";
export const SENTIMENTS = ["positive", "neutral", "negative", "mixed", "uncertain", "unanalysed"] as const;
export type SentimentKey = (typeof SENTIMENTS)[number];
export const LANGUAGES = ["ar-DZ", "ar", "fr", "en", "kab"] as const;
export const CONTENTS = ["post", "comment", "article"] as const;
// Where a mention is from (backend relevance.py): Algeria, not located, abroad.
export const ZONES = ["dz", "unknown", "foreign"] as const;
export type ContentKey = (typeof CONTENTS)[number];
export const PERIODS = ["24h", "7d", "30d", "90d"] as const;
export type PeriodKey = (typeof PERIODS)[number];
export const TABS = ["executive", "insights", "sentiment", "competition", "crisis", "audience", "press"] as const;
export type TabKey = (typeof TABS)[number];

export type Reason = "sample_too_small" | "choose_brand" | "not_collected_yet";

export interface Kpi {
  value: number | null;
  previous: number | null;
  change: number | null;
  available: boolean;
  reason: Reason | null;
  sample: number | null;
  coverage: number | null;
  series: (number | null)[];
}

export interface Bucket { t: string; volume: number; engagement: number; reach: number }
export interface ChartEvent {
  t: string; kind: "crisis" | "annotation"; id: string;
  severity: string | null; status: string | null; label: string | null;
}
export interface Tag { id: string; name: string; color: string; mentions?: number }
export interface AnnotationItem { id: string; occurred_at: string; label: string; brand_id: string | null }
export interface Compared {
  entity: string; score: number | null; volume: number; engagement: number; channels: number;
  nss: number | null; is_brand: boolean;
}
export interface Presence {
  value: number | null; previous: number | null; available: boolean; reason: Reason | null;
  entity: string | null; compared: Compared[]; weights: Record<string, number>;
}
export interface Step { key: string; base: number; value: number; delta: number }

export interface Executive {
  period: {
    start: string; end: string; previous_start: string; previous_end: string;
    granularity: "hour" | "day"; timezone: string;
  };
  kpis: Record<"volume" | "engagement" | "nss" | "presence" | "reach", Kpi>;
  timeline: Bucket[];
  events: ChartEvent[];
  presence: Presence;
  sentiment: { counts: Record<SentimentKey, number>; total: number; analysed: number };
  nss: { value: number | null; previous: number | null; sample: number; previous_sample: number; min_sample: number };
  growth: Step[];
}

export interface DrilldownPage { total: number; limit: number; offset: number; items: Mention[] }
/** Tab "Insights": the five most important signals of the period, by impact. */
export interface InsightItem {
  kind: string; tone: "risk" | "opportunity" | "info"; impact: number; mentions: number;
  params: Record<string, string | number>; drill: import("./drilldown").Drilldown | null;
  url: string | null; text: string | null;
}
export interface StrategicInsight {
  title: string; category: string; tone: "risk" | "opportunity" | "info";
  insight: string; implication: string; action: string; mentions: number; share: number | null;
  drill: import("./drilldown").Drilldown | null;
  evidence: { id: string; excerpt: string; url: string | null; channel: string; sentiment: string }[];
}
export interface InsightsOut {
  period_start: string; period_end: string; total: number; mode: "strategic" | "signals";
  strategic: StrategicInsight[]; signals: InsightItem[];
}
/** Tab "Revue de presse": web articles and social posts (never comments). */
export interface PressReview {
  articles: number; posts: number; sentiment: Record<string, number>;
  sources: { label: string; channel: string; count: number }[]; page: DrilldownPage;
}

export interface ChannelSentiment { channel: string; positive: number; neutral: number; negative: number; other: number }
export interface SentimentBucket { t: string; positive: number; neutral: number; negative: number }
export interface Share { key: string; count: number; share: number | null }
export interface SankeyNode { id: string; level: "channel" | "topic" | "sentiment"; key: string; value: number }
export interface SankeyLink { source: string; target: string; value: number }

export interface SentimentTab {
  period: Executive["period"];
  total: number;
  analysed: number;
  others: { mixed: number; uncertain: number; unanalysed: number };
  by_channel: ChannelSentiment[];
  timeline: SentimentBucket[];
  emotions: Share[];
  intents: Share[];
  sankey_nodes: SankeyNode[];
  sankey_links: SankeyLink[];
  topics_shown: number;
  topics_total: number;
}

export interface EntityRow {
  entity: string; is_brand: boolean; volume: number; engagement: number; sov_volume: number; sov_engagement: number;
  positive: number; neutral: number; negative: number; other: number; analysed: number; nss: number | null;
  matrix_nss?: number | null;     // positioning matrix: NSS on whatever was analysed (≥ 1)
}
export interface CompetitionTab {
  period: Executive["period"];
  available: boolean;
  reason: Reason | null;
  brand: string | null;
  entities: EntityRow[];
  timeline: { t: string; counts: Record<string, number>; shares: Record<string, number> }[];
  medians: { volume?: number | null; nss?: number | null };
  topics: { topic: string; counts: Record<string, number>; shares: Record<string, number | null> }[];
}

export interface VelocityPoint { t: string; value: number; mean: number; upper: number; anomalous: boolean }
export interface Detractor { source: string; label: string; channel: string; negative: number; total: number; engagement: number; url: string | null }
export interface CrisisItem {
  id: string; started_at: string; last_detected_at: string; resolved_at: string | null;
  severity: string; status: string; peak_negative: number;
}
export interface CrisisTab {
  period: Executive["period"];
  window_start: string;
  window_end: string;
  velocity: VelocityPoint[];
  anomalies: number;
  sigmas: number;
  min_count: number;
  detractors: Detractor[];
  crises: CrisisItem[];
  emerging: { day: string; topic: string; count: number; expected: number }[];
  /** Found on the period itself: themes (topics, products, words) and crises. */
  themes?: { label: string; kind: "topic" | "product" | "word"; status: "new" | "rising" | "critical";
             count: number; previous: number; negative: number; negative_share: number; drill: Drilldown }[];
  detected?: { kind: "spike" | "sustained"; subject: string | null; severity: "MEDIUM" | "HIGH" | "CRITICAL";
               started: string; ended: string; negative: number; negative_share: number; sources: number;
               threats: number; drill: Drilldown }[];
}

export interface AudienceTab {
  period: Executive["period"];
  total: number;
  topics: { topic: string; volume: number; positive: number; negative: number; nss: number | null }[];
  words: { word: string; count: number; positive: number; negative: number; neutral: number }[];
  hashtag_cloud?: { word: string; count: number; positive: number; negative: number; neutral: number }[];
  emoji_cloud?: { word: string; count: number; positive: number; negative: number; neutral: number }[];
  trends?: { comparable: boolean; start: string | null; end: string | null; previous_start: string | null; total: number } & Record<"words" | "hashtags" | "emojis",
    { word: string; count: number; previous: number; share: number; previous_share: number; rise: number; positive: number; negative: number; neutral: number }[]>;
  hashtags: { key: string; count: number; avg_engagement: number | null }[];
  emojis: { key: string; count: number; avg_engagement: number | null }[];
  heatmap: { weekday: number; hour: number; count: number }[];
  sources: { source: string; label: string; channel: string; volume: number; engagement: number;
             positive: number; negative: number; nss: number | null }[];
  influencers: { source: string; label: string; channel: string; followers: number | null; mentions: number;
                 engagement: number; rate: number | null; sentiment: string }[];
}

export interface Geography {
  total: number;
  located: number;
  wilayas: { code: string; name_fr: string; name_ar: string; count: number; positive: number; negative: number; nss: number | null }[];
}
export interface Spread { source: string; label: string; channel: string; published_at: string | null; url: string;
  same_text: boolean; via: string; hours: number; comments: number; reactions: number; shares: number }
export interface MediaFlow { source: string; target: string; stories: number; relays: number; hours: number }
export interface Propagation {
  cascades: { id: string; title: string; url: string; origin: Spread; reposts: Spread[]; hours_to_last: number; public: number }[];
  flows: MediaFlow[];
  conversations: { id: string; excerpt: string; url: string; channel: string; label: string; comments: number }[];
}
