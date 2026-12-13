"use client";

// Tab "Revue de presse": the web articles and social-network posts of the period (never the
// comments), grouped by day, newest or most engaging first, with the sources that published
// most. Printed in the report (first 100 items).
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useI18n } from "@/components/providers";
import { toApiQuery, type PageFilters } from "@/lib/analytics/filters";
import { fmtNumber } from "@/lib/analytics/format";
import type { Drilldown } from "@/lib/analytics/drilldown";
import type { PressReview } from "@/lib/analytics/types";
import { api } from "@/lib/api";
import { ChartCard } from "./ChartCard";
import { MentionRow } from "./DrilldownDrawer";
import { useOptionLabel } from "./labels";

const PAGE = 30;

export function PressTab({ filters, print = false }: {
  filters: PageFilters; onDrill?: (d: Drilldown, title: string) => void; print?: boolean;
}) {
  const { t, locale } = useI18n();
  const label = useOptionLabel();
  const [sort, setSort] = useState<"recent" | "engagement">("recent");
  const [pages, setPages] = useState(1);
  const qs = toApiQuery(filters);
  qs.set("sort", sort);
  qs.set("limit", String(print ? 100 : PAGE * pages));
  const key = qs.toString();
  const q = useQuery({
    queryKey: ["analytics", "press", key],
    queryFn: () => api.get<PressReview>(`/analytics/press?${key}`),
    placeholderData: (prev) => prev,
  });
  const x = q.data;
  if (q.error) return <p className="text-sm text-signal-neg">{t("common.error")}</p>;
  if (!x) return <p className="text-sm text-ink-mute">{t("common.loading")}</p>;

  const day = (iso: string) => new Date(iso).toLocaleDateString(locale === "ar" ? "ar-DZ" : locale === "en" ? "en-GB" : "fr-FR",
    { weekday: "long", day: "numeric", month: "long", year: "numeric" });
  let last = "";
  const sentiments = ["positive", "neutral", "negative"] as const;
  const analysed = sentiments.reduce((n, s) => n + (x.sentiment[s] ?? 0), 0);

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-3">
        <Stat label={t("an.press.articles")} value={fmtNumber(x.articles, locale)} />
        <Stat label={t("an.press.posts")} value={fmtNumber(x.posts, locale)} />
        <Stat label={t("an.press.tone")}
              value={analysed ? sentiments.map((s) => `${Math.round(((x.sentiment[s] ?? 0) / analysed) * 100)} %`).join(" · ") : "—"}
              hint={analysed ? sentiments.map((s) => label("sentiment", s)).join(" · ") : t("an.press.noTone")} />
      </div>
      <div className="grid gap-6 lg:grid-cols-[1fr_18rem]">
        <ChartCard title={t("an.press.title")} info={t("an.i.press")} file="revue-de-presse">
          {!print && (
            <div className="mb-3 flex flex-wrap items-center gap-3 text-sm">
              <span className="text-ink-mute">{t("an.press.sort")}</span>
              {(["recent", "engagement"] as const).map((s) => (
                <button key={s} onClick={() => { setSort(s); setPages(1); }}
                        className={sort === s ? "font-medium text-brand" : "text-ink-soft hover:underline"}>
                  {t(`an.press.sort.${s}`)}
                </button>
              ))}
              <span className="ms-auto text-xs text-ink-mute">{t("an.press.count", { shown: x.page.items.length, total: x.page.total })}</span>
            </div>
          )}
          {x.page.total === 0 ? <p className="text-sm text-ink-mute">{t("an.press.empty")}</p> : (
            <ul className="divide-y divide-line">
              {x.page.items.map((m) => {
                const d = day(m.published_at ?? m.collected_at);
                const heading = sort === "recent" && d !== last;
                last = d;
                return (
                  <li key={m.id}>
                    {heading && <p className="mt-3 text-xs font-medium uppercase tracking-wide text-ink-soft first:mt-0">{d}</p>}
                    <ul><MentionRow m={m} /></ul>
                  </li>
                );
              })}
            </ul>
          )}
          {!print && x.page.items.length < x.page.total && (
            <div className="mt-3 text-center">
              <button className="text-sm text-brand hover:underline" disabled={q.isFetching} onClick={() => setPages(pages + 1)}>
                {q.isFetching ? t("common.loading") : t("an.more")}
              </button>
            </div>
          )}
        </ChartCard>
        <ChartCard title={t("an.press.sources")} file="revue-de-presse-sources">
          {x.sources.length === 0 ? <p className="text-sm text-ink-mute">—</p> : (
            <ol className="space-y-1.5 text-sm">
              {x.sources.map((s) => (
                <li key={`${s.channel}-${s.label}`} className="flex items-center justify-between gap-2">
                  <span className="truncate" dir="auto" title={s.label}>{s.label}</span>
                  <span className="shrink-0 text-xs text-ink-mute">{label("channel", s.channel)} · {fmtNumber(s.count, locale)}</span>
                </li>
              ))}
            </ol>
          )}
        </ChartCard>
      </div>
    </div>
  );
}

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="card p-4">
      <p className="text-xs text-ink-mute">{label}</p>
      <p className="mt-1 text-2xl font-semibold tabular-nums">{value}</p>
      {hint && <p className="mt-1 text-xs text-ink-mute">{hint}</p>}
    </div>
  );
}
