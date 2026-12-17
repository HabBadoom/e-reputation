"use client";

// Tab "Insights": what the conversation means for the business (board, CEO, CMO, CCO): at most
// five insights written from the mentions themselves, each with what people say, the business
// implication, a recommended action and the mentions that support it. Without them, the
// quantitative signals of the period, ranked by impact.
import { useQuery } from "@tanstack/react-query";
import { useI18n } from "@/components/providers";
import type { Drilldown } from "@/lib/analytics/drilldown";
import { toApiQuery, type PageFilters } from "@/lib/analytics/filters";
import { fmtNumber } from "@/lib/analytics/format";
import type { InsightItem, InsightsOut, StrategicInsight } from "@/lib/analytics/types";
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
      {x.mode === "strategic" && x.strategic.length > 0 ? (
        <ol className="space-y-4">
          {x.strategic.map((i, n) => <StrategicCard key={n} n={n + 1} i={i} print={print} onDrill={onDrill} />)}
        </ol>
      ) : x.signals.length === 0 ? (
        <p className="card p-4 text-sm text-ink-mute">{t("an.insights.none")}</p>
      ) : (
        <ol className="space-y-3">
          {x.signals.map((i, n) => {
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
      <p className="text-xs text-ink-mute">{t(x.mode === "strategic" && x.strategic.length ? "an.insights.noteStrategic" : "an.insights.note")}</p>
    </section>
  );
}

function StrategicCard({ n, i, print, onDrill }: {
  n: number; i: StrategicInsight; print: boolean; onDrill?: (d: Drilldown, title: string) => void;
}) {
  const { t, locale } = useI18n();
  const label = useOptionLabel();
  const tone = TONE[i.tone];
  const cat = `an.insights.cat.${i.category}`;
  return (
    <li className="card space-y-3 p-5">
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <span aria-hidden className="text-lg font-semibold tabular-nums text-ink-mute">{n}</span>
        <span className="rounded border border-line px-2 py-0.5 text-ink-soft">{hasMessage(cat) ? t(cat as MessageKey) : i.category}</span>
        <span className={`font-medium ${tone.text}`}>{tone.mark} {t(`an.insights.tone.${i.tone}` as MessageKey)}</span>
        <span className="text-ink-mute tabular-nums">
          {t("an.insights.mentions", { n: fmtNumber(i.mentions, locale) })}
          {i.share !== null && ` · ${i.share} %`}
        </span>
      </div>
      <h3 className="text-base font-semibold" dir="auto">{i.title}</h3>
      <p className="text-sm" dir="auto">{i.insight}</p>
      <dl className="grid gap-2 text-sm md:grid-cols-2">
        <div className="rounded bg-paper-sunk p-3">
          <dt className="text-xs font-medium uppercase tracking-wide text-ink-soft">{t("an.insights.implication")}</dt>
          <dd className="mt-1" dir="auto">{i.implication}</dd>
        </div>
        <div className="rounded bg-brand-tint p-3">
          <dt className="text-xs font-medium uppercase tracking-wide text-brand-strong">{t("an.insights.action")}</dt>
          <dd className="mt-1" dir="auto">{i.action}</dd>
        </div>
      </dl>
      {i.evidence.length > 0 && (
        <div className="space-y-1">
          <p className="text-xs font-medium text-ink-soft">{t("an.insights.voices")}</p>
          <ul className="space-y-1">
            {i.evidence.map((e) => (
              <li key={e.id} className="flex gap-2 text-xs text-ink-soft">
                <span className="shrink-0">{label("channel", e.channel)}</span>
                {e.url && !print
                  ? <a href={e.url} target="_blank" rel="noreferrer noopener" className="line-clamp-2 hover:underline" dir="auto">« {e.excerpt} »</a>
                  : <span className="line-clamp-2" dir="auto">« {e.excerpt} »</span>}
              </li>
            ))}
          </ul>
        </div>
      )}
      {!print && i.drill && onDrill && (
        <button type="button" className="text-xs text-brand hover:underline" onClick={() => i.drill && onDrill(i.drill, i.title)}>
          {t("an.seeMentions")}
        </button>
      )}
    </li>
  );
}
