"use client";

// "What to remember": findings computed from the same numbers as the charts, each with a
// link to the mentions behind it.
import { useQuery } from "@tanstack/react-query";
import { useI18n } from "@/components/providers";
import type { Drilldown } from "@/lib/analytics/drilldown";
import { toApiQuery, type PageFilters } from "@/lib/analytics/filters";
import { api } from "@/lib/api";
import type { MessageKey } from "@/lib/i18n";
import { useOptionLabel } from "./labels";

interface Finding { key: string; tone: "good" | "bad" | "info"; params: Record<string, string | number>; drill: Drilldown | null }

export function Insights({ filters, onDrill }: { filters: PageFilters; onDrill: (d: Drilldown, title: string) => void }) {
  const { t } = useI18n();
  const label = useOptionLabel();
  const key = toApiQuery(filters).toString();
  const q = useQuery({ queryKey: ["analytics", "insights", key], queryFn: () => api.get<Finding[]>(`/analytics/insights?${key}`) });
  if (!q.data?.length) return null;
  const params = (f: Finding) => {
    const p: Record<string, string | number> = { ...f.params };
    if (typeof p.channel === "string") p.channel = label("channel", p.channel);
    if (typeof p.emotion === "string") p.emotion = label("emotion", p.emotion);
    return p;
  };
  return (
    <section className="card p-4" aria-labelledby="insights-title">
      <h2 id="insights-title" className="mb-2 text-sm font-semibold">{t("an.insights")}</h2>
      <ul className="space-y-1.5 text-sm">
        {q.data.map((f, i) => {
          const text = t(`an.ins.${f.key}` as MessageKey, params(f));
          return (
            <li key={i} className="flex items-start gap-2">
              <span aria-hidden className={f.tone === "bad" ? "text-signal-neg" : f.tone === "good" ? "text-signal-pos" : "text-ink-mute"}>
                {f.tone === "bad" ? "▲" : f.tone === "good" ? "●" : "■"}
              </span>
              <span className="flex-1">{text}</span>
              {f.drill && (
                <button type="button" className="no-print whitespace-nowrap text-xs text-brand hover:underline"
                        onClick={() => f.drill && onDrill(f.drill, text)}>{t("an.seeMentions")}</button>
              )}
            </li>
          );
        })}
      </ul>
      <p className="mt-2 text-xs text-ink-mute">{t("an.insightsNote")}</p>
    </section>
  );
}
