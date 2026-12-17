"use client";

// Tab "Insights": the five most important signals of the period (same filters as the page),
// ranked by impact. Each one shows its key numbers and opens the mentions behind it. The
// sentence is written by the AI from the numbers when available, else from a template.
import { useQuery } from "@tanstack/react-query";
import { useI18n } from "@/components/providers";
import type { Drilldown } from "@/lib/analytics/drilldown";
import { toApiQuery, type PageFilters } from "@/lib/analytics/filters";
import { fmtNumber } from "@/lib/analytics/format";
import type { InsightItem, InsightsOut } from "@/lib/analytics/types";
import { api } from "@/lib/api";
import { hasMessage, type MessageKey } from "@/lib/i18n";
import { useOptionLabel } from "./labels";

const TONE = {
  risk: { mark: "▲", text: "text-signal-neg", bar: "bg-signal-neg" },
  opportunity: { mark: "●", text: "text-signal-pos", bar: "bg-signal-pos" },
  info: { mark: "■", text: "text-ink-mute", bar: "bg-ink-mute" },
} as const;

export function InsightsTab({ filters, onDrill, print = false }: {
  filters: PageFilters; onDrill?: (d: Drilldown, title: string) => void; print?: boolean;
}) {
  const { t, locale } = useI18n();
  const label = useOptionLabel();
  const qs = toApiQuery(filters);
  qs.set("lang", locale);
  const key = qs.toString();
  const q = useQuery({ queryKey: ["analytics", "top-insights", key], queryFn: () => api.get<InsightsOut>(`/analytics/top-insights?${key}`) });
  if (q.error) return <p className="text-sm text-signal-neg">{t("common.error")}</p>;
  if (!q.data) return <p className="text-sm text-ink-mute">{t("common.loading")}</p>;
  const x = q.data;

  const words = (v: string | number) => String(v).replace(/_/g, " ");
  const sentence = (i: InsightItem) => {
    if (i.text) return i.text;
    const p: Record<string, string | number> = { ...i.params };
    if (typeof p.channel === "string") p.channel = label("channel", p.channel);
    if (typeof p.topic === "string") p.topic = words(p.topic);
    if (typeof p.sentiment === "string") p.sentiment = label("sentiment", p.sentiment);
    const k = `an.insight.${i.kind}`;
    return hasMessage(k) ? t(k as MessageKey, p) : words(i.kind);
  };

  return (
    <section aria-labelledby="insights-tab-title" className="space-y-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="insights-tab-title" className="text-lg font-semibold">{t("an.insights.title")}</h2>
        <p className="text-xs text-ink-mute">{t("an.insights.base", { n: fmtNumber(x.total, locale) })}</p>
      </div>
      {x.items.length === 0 ? (
        <p className="card p-4 text-sm text-ink-mute">{t("an.insights.none")}</p>
      ) : (
        <ol className="space-y-3">
          {x.items.map((i, n) => {
            const text = sentence(i);
            const tone = TONE[i.tone];
            return (
              <li key={`${i.kind}-${n}`} className="card flex gap-4 p-4">
                <span aria-hidden className="w-6 shrink-0 text-2xl font-semibold tabular-nums text-ink-mute">{n + 1}</span>
                <div className="min-w-0 flex-1 space-y-2">
                  <p className="flex items-start gap-2 text-sm">
                    <span aria-hidden className={tone.text}>{tone.mark}</span>
                    <span className="flex-1" dir="auto">{text}</span>
                  </p>
                  {i.kind === "viral" && i.params.title && (
                    <p className="truncate text-xs text-ink-soft" dir="auto">« {String(i.params.title)} »</p>
                  )}
                  <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-ink-soft">
                    <span className={tone.text}>{t(`an.insights.tone.${i.tone}` as MessageKey)}</span>
                    <span className="flex items-center gap-2">
                      {t("an.insights.impact")}
                      <span className="inline-block h-1.5 w-24 overflow-hidden rounded bg-paper-sunk" aria-hidden>
                        <span className={`block h-full ${tone.bar}`} style={{ width: `${i.impact}%` }} />
                      </span>
                      <span className="tabular-nums">{i.impact}/100</span>
                    </span>
                    <span className="tabular-nums">{t("an.insights.mentions", { n: fmtNumber(i.mentions, locale) })}</span>
                    {!print && i.drill && onDrill && (
                      <button type="button" className="text-brand hover:underline" onClick={() => i.drill && onDrill(i.drill, text)}>
                        {t("an.seeMentions")}
                      </button>
                    )}
                    {!print && i.url && (
                      <a href={i.url} target="_blank" rel="noreferrer noopener" className="text-brand hover:underline">{t("an.insights.open")}</a>
                    )}
                  </div>
                </div>
              </li>
            );
          })}
        </ol>
      )}
      <p className="text-xs text-ink-mute">{t("an.insights.note")}</p>
    </section>
  );
}
