"use client";

// Tab 3 — competition: share of voice (#11, volume or engagement), its evolution (#12),
// positioning matrix volume × NSS (#13), sentiment by competitor (#14), topics compared (#15).
// The brand is compared with its followed competitors (products apart: like for like).
import { useQuery } from "@tanstack/react-query";
import type { EChartsCoreOption } from "echarts/core";
import { useMemo, useRef, useState } from "react";
import { useI18n } from "@/components/providers";
import {
  entityDrill, entitySentimentDrill, entityTimeDrill, entityTopicDrill, type Drilldown,
} from "@/lib/analytics/drilldown";
import { toApiQuery, type PageFilters } from "@/lib/analytics/filters";
import { fmtBucket, fmtNumber, fmtPercent } from "@/lib/analytics/format";
import type { CompetitionTab as Data } from "@/lib/analytics/types";
import { api } from "@/lib/api";
import { CATEGORICAL, COLORS } from "@/lib/echarts";
import type { MessageKey } from "@/lib/i18n";
import { ChartCard, ChartState } from "./ChartCard";
import { EChart, type EChartHandle } from "./EChart";
import { useOptionLabel } from "./labels";

const MAIN = ["positive", "neutral", "negative"] as const;
const SENT_COLOR = { positive: COLORS.positive, neutral: COLORS.neutral, negative: COLORS.negative };

export function CompetitionTab({ filters, onDrill }: {
  filters: PageFilters;
  onDrill: (d: Drilldown, title: string) => void;
}) {
  const { t, locale } = useI18n();
  const label = useOptionLabel();
  const [metric, setMetric] = useState<"volume" | "engagement">("volume");
  const key = toApiQuery(filters).toString();
  const q = useQuery({
    queryKey: ["analytics", "competition", key],
    queryFn: () => api.get<Data>(`/analytics/competition?${key}`),
    placeholderData: (prev) => prev,
  });
  const x = q.data;
  const r11 = useRef<EChartHandle>(null), r12 = useRef<EChartHandle>(null), r13 = useRef<EChartHandle>(null);
  const r14 = useRef<EChartHandle>(null), r15 = useRef<EChartHandle>(null);

  // one colour per entity, the brand always in the brand colour
  const colors = useMemo(() => {
    const out: Record<string, string> = {};
    let i = 1;
    for (const e of x?.entities ?? []) out[e.entity] = e.is_brand ? COLORS.brand : CATEGORICAL[i++ % CATEGORICAL.length];
    return out;
  }, [x]);
  const names = useMemo(() => (x?.entities ?? []).map((e) => e.entity), [x]);
  const n = (v: number) => fmtNumber(v, locale);

  const sov = useMemo<EChartsCoreOption | null>(() => {
    if (!x?.entities.length) return null;
    const value = (e: Data["entities"][number]) => (metric === "volume" ? e.sov_volume : e.sov_engagement);
    if (!x.entities.some((e) => value(e) > 0)) return null;
    return {
      tooltip: { trigger: "item", formatter: "{b} : {c} %" },
      series: [{ type: "pie", radius: ["52%", "80%"], label: { show: false },
                 itemStyle: { borderColor: COLORS.paper, borderWidth: 2 },
                 data: x.entities.map((e) => ({ name: e.entity, value: value(e), itemStyle: { color: colors[e.entity] } })) }],
    };
  }, [x, metric, colors]);

  const sovTime = useMemo<EChartsCoreOption | null>(() => {
    if (!x || !x.timeline.some((b) => Object.values(b.counts).some(Boolean))) return null;
    const { granularity, timezone } = x.period;
    return {
      grid: { left: 44, right: 16, top: 36, bottom: 28 },
      legend: { top: 0, left: 0 },
      tooltip: { trigger: "axis", valueFormatter: (v: number) => `${fmtNumber(v, locale)} %` },
      xAxis: { type: "category", data: x.timeline.map((b) => fmtBucket(b.t, granularity, locale, timezone)) },
      yAxis: { type: "value", max: 100, axisLabel: { formatter: "{value} %" } },
      series: names.map((e) => ({
        type: "line", name: e, smooth: true, symbolSize: 5, connectNulls: false,
        lineStyle: { width: x.entities.find((r) => r.entity === e)?.is_brand ? 3 : 1.5, color: colors[e] },
        itemStyle: { color: colors[e] },
        data: x.timeline.map((b) => (Object.values(b.counts).some(Boolean) ? b.shares[e] : null)),
      })),
    };
  }, [x, names, colors, locale]);

  // Every entity with at least one analysed mention is placed; under the minimum sample its
  // point is pale with a dashed border and a "*" (indicative position).
  const MIN = 10;
  const placed = useMemo(() => (x?.entities ?? []).filter((e) => (e.matrix_nss ?? e.nss) !== null && (e.matrix_nss ?? e.nss) !== undefined), [x]);
  const pos = (e: Data["entities"][number]) => (e.matrix_nss ?? e.nss ?? 0);
  const matrix = useMemo<EChartsCoreOption | null>(() => {
    if (!x || placed.length < 1) return null;
    const maxEng = Math.max(1, ...placed.map((e) => e.engagement));
    const mv = x.medians.volume ?? 0, mn = x.medians.nss ?? 0;
    const corner = (text: string, pos: Record<string, string | number>) => ({
      type: "text", ...pos, silent: true, style: { text, fill: COLORS.mute, fontSize: 11 } });
    return {
      grid: { left: 62, right: 24, top: 24, bottom: 44 },
      tooltip: { trigger: "item", formatter: (p: { dataIndex: number }) => {
        const e = placed[p.dataIndex];
        return `${e.entity}<br/>${t("an.k.volume")} : ${n(e.volume)}<br/>${t("an.k.nss")} : ${pos(e) > 0 ? "+" : ""}${n(pos(e))}<br/>${t("an.k.engagement")} : ${n(e.engagement)}<br/>${t("an.col.sample")} : ${n(e.analysed)}${e.analysed < MIN ? ` — ${t("an.lowSample")}` : ""}`;
      } },
      xAxis: { type: "value", name: t("an.k.volume"), nameLocation: "middle", nameGap: 28, minInterval: 1, scale: true },
      yAxis: { type: "value", name: t("an.k.nss"), nameLocation: "middle", nameGap: 40, min: -100, max: 100, interval: 50 },
      graphic: [
        corner(t("an.q.leaders"), { right: 32, top: 30 }), corner(t("an.q.fragile"), { right: 32, bottom: 52 }),
        corner(t("an.q.discreet"), { left: 60, top: 30 }), corner(t("an.q.behind"), { left: 60, bottom: 52 }),
      ],
      series: [{
        type: "scatter",
        data: placed.map((e) => {
          const low = e.analysed < MIN;
          return { value: [e.volume, pos(e)], name: low ? `${e.entity}*` : e.entity,
                   symbolSize: 14 + 36 * Math.sqrt(e.engagement / maxEng),
                   itemStyle: { color: colors[e.entity], opacity: low ? 0.4 : 0.85,
                                borderColor: low ? colors[e.entity] : COLORS.paper, borderType: low ? "dashed" : "solid", borderWidth: low ? 2 : 1 } };
        }),
        label: { show: true, position: "top", color: COLORS.ink, fontWeight: 600, formatter: "{b}" },
        markLine: { symbol: "none", silent: true, lineStyle: { color: COLORS.mute, type: "dashed" }, label: { show: false },
                    data: [{ xAxis: mv }, { yAxis: mn }] },
      }],
    };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [x, placed, colors, locale, t]);

  const sentBy = useMemo<EChartsCoreOption | null>(() => {
    if (!x?.entities.some((e) => e.positive + e.neutral + e.negative)) return null;
    return {
      grid: { left: 8, right: 16, top: 36, bottom: 8, containLabel: true },
      legend: { top: 0, left: 0 },
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
      xAxis: { type: "category", data: names },
      yAxis: { type: "value", minInterval: 1 },
      series: MAIN.map((s) => ({ type: "bar", name: label("sentiment", s), barMaxWidth: 28,
                                 itemStyle: { color: SENT_COLOR[s] }, data: x.entities.map((e) => e[s]) })),
    };
  }, [x, names, label]);

  const topics = useMemo<EChartsCoreOption | null>(() => {
    if (!x?.topics.length) return null;
    return {
      grid: { left: 8, right: 24, top: 36, bottom: 8, containLabel: true },
      legend: { top: 0, left: 0 },
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" },
                 valueFormatter: (v: number) => fmtPercent(v / 100, locale, 1) },
      xAxis: { type: "value", axisLabel: { formatter: "{value} %" } },
      yAxis: { type: "category", inverse: true, data: x.topics.map((r) => r.topic) },
      series: names.map((e) => ({ type: "bar", name: e, barMaxWidth: 14, itemStyle: { color: colors[e] },
                                  data: x.topics.map((r) => Math.round((r.shares[e] ?? 0) * 1000) / 10) })),
    };
  }, [x, names, colors, locale]);

  if (q.isLoading) {
    return <div className="grid gap-4 lg:grid-cols-2" aria-busy="true">
      {[0, 1, 2, 3].map((i) => <ChartState key={i} kind="loading" height={300} />)}
    </div>;
  }
  if (q.error || !x) return <ChartState kind="error" height={200} onRetry={() => void q.refetch()} />;
  if (!x.available) return <ChartState kind="unavailable" height={200} message={t(`an.reason.${x.reason ?? "choose_brand"}` as MessageKey)} />;
  if (!x.entities.length) return <ChartState kind="empty" height={200} />;
  if (x.entities.length < 2) return <ChartState kind="unavailable" height={200} message={t("an.noCompetitor")} />;

  const sovValue = (e: Data["entities"][number]) => (metric === "volume" ? e.sov_volume : e.sov_engagement);
  return (
    <div className="space-y-4" aria-busy={q.isFetching}>
      <div className="grid gap-4 lg:grid-cols-3">
        <ChartCard title={t("an.c11")} info={t("an.i.c11")} chart={r11} file="share-of-voice"
                   data={{ columns: [t("an.col.entity"), t("an.k.volume"), `${t("an.c11")} (${t("an.k.volume")})`, t("an.k.engagement"), `${t("an.c11")} (${t("an.k.engagement")})`],
                           rows: x.entities.map((e) => [e.entity, e.volume, e.sov_volume, e.engagement, e.sov_engagement]) }}>
          <div className="mb-2 flex rounded border border-line bg-paper-raised p-0.5 text-xs" role="group" aria-label={t("an.sovBy")}>
            {(["volume", "engagement"] as const).map((m) => (
              <button key={m} type="button" aria-pressed={metric === m} onClick={() => setMetric(m)}
                      className={`flex-1 rounded px-2 py-1 ${metric === m ? "bg-volt font-medium text-volt-ink" : "text-ink-soft hover:bg-paper-sunk"}`}>
                {t(m === "volume" ? "an.k.volume" : "an.k.engagement")}
              </button>
            ))}
          </div>
          {sov ? (
            <>
              <EChart ref={r11} option={sov} height={180} label={t("an.c11")}
                      onClick={(p) => { const e = x.entities[p.dataIndex]; if (e) onDrill(entityDrill(e.entity), `${t("an.c11")} — ${e.entity}`); }} />
              <ul className="mt-2 space-y-1 text-sm">
                {x.entities.map((e) => (
                  <li key={e.entity}>
                    <button type="button" className="flex w-full items-center gap-2 rounded px-1 py-0.5 text-start hover:bg-paper-sunk"
                            onClick={() => onDrill(entityDrill(e.entity), `${t("an.c11")} — ${e.entity}`)}>
                      <span className="h-3 w-3 shrink-0 rounded-sm" style={{ background: colors[e.entity] }} aria-hidden />
                      <span dir="auto" className={`flex-1 ${e.is_brand ? "font-semibold" : ""}`}>{e.entity}</span>
                      <span className="tabular-nums text-ink-soft">{n(metric === "volume" ? e.volume : e.engagement)}</span>
                      <span className="w-14 text-end tabular-nums font-medium">{fmtNumber(sovValue(e), locale)} %</span>
                    </button>
                  </li>
                ))}
              </ul>
            </>
          ) : <ChartState kind="empty" height={220} message={metric === "engagement" ? t("an.noEngagement") : undefined} />}
        </ChartCard>

        <ChartCard title={t("an.c12")} info={t("an.i.c12")} chart={r12} file="share-of-voice-over-time" className="lg:col-span-2"
                   data={{ columns: [t("an.col.period"), ...names],
                           rows: x.timeline.map((b) => [fmtBucket(b.t, x.period.granularity, locale, x.period.timezone), ...names.map((e) => b.shares[e] ?? 0)]) }}>
          {sovTime ? (
            <EChart ref={r12} option={sovTime} height={300} label={t("an.c12")}
                    onClick={(p) => {
                      const e = names[p.seriesIndex ?? -1], b = x.timeline[p.dataIndex];
                      if (e && b?.counts[e]) onDrill(entityTimeDrill(e, b, x.period.granularity),
                        `${e} — ${fmtBucket(b.t, x.period.granularity, locale, x.period.timezone)}`);
                    }} />
          ) : <ChartState kind="empty" height={300} />}
        </ChartCard>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <ChartCard title={t("an.c13")} info={t("an.i.c13")} chart={r13} file="positioning-matrix"
                   data={{ columns: [t("an.col.entity"), t("an.k.volume"), t("an.k.nss"), t("an.k.engagement"), t("an.col.sample")],
                           rows: x.entities.map((e) => [e.entity, e.volume, e.nss, e.engagement, e.analysed]) }}>
          {matrix ? (
            <EChart ref={r13} option={matrix} height={340} label={t("an.c13")}
                    onClick={(p) => { const e = placed[p.dataIndex]; if (e) onDrill(entityDrill(e.entity), `${t("an.c13")} — ${e.entity}`); }} />
          ) : <ChartState kind="unavailable" height={300} message={t("an.matrixNone")} />}
          {placed.some((e) => e.analysed < MIN) && (
            <p className="mt-2 text-xs text-ink-mute">{t("an.matrixLow", { min: MIN })}</p>
          )}
          {x.entities.some((e) => !placed.includes(e)) && (
            <p className="mt-2 text-xs text-ink-mute">
              {t("an.notPlaced", { list: x.entities.filter((e) => !placed.includes(e)).map((e) => e.entity).join(", ") })}
            </p>
          )}
        </ChartCard>

        <ChartCard title={t("an.c14")} info={t("an.i.c14")} chart={r14} file="sentiment-by-competitor"
                   data={{ columns: [t("an.col.entity"), ...MAIN.map((s) => label("sentiment", s)), t("an.col.others"), t("an.k.nss")],
                           rows: x.entities.map((e) => [e.entity, e.positive, e.neutral, e.negative, e.other, e.nss]) }}>
          {sentBy ? (
            <EChart ref={r14} option={sentBy} height={300} label={t("an.c14")}
                    onClick={(p) => {
                      const e = x.entities[p.dataIndex], s = MAIN[p.seriesIndex ?? -1];
                      if (e && s && e[s]) onDrill(entitySentimentDrill(e.entity, s), `${e.entity} — ${label("sentiment", s)}`);
                    }} />
          ) : <ChartState kind="empty" height={300} />}
        </ChartCard>
      </div>

      <ChartCard title={t("an.c15")} info={t("an.i.c15")} chart={r15} file="topics-compared"
                 data={{ columns: [t("an.col.topic"), ...names.flatMap((e) => [`${e}`, `${e} %`])],
                         rows: x.topics.map((r) => [r.topic, ...names.flatMap((e) => [r.counts[e] ?? 0, r.shares[e] === null ? null : Math.round((r.shares[e] ?? 0) * 1000) / 10])]) }}>
        {topics ? (
          <EChart ref={r15} option={topics} height={Math.max(220, 60 + x.topics.length * (14 * names.length + 18))} label={t("an.c15")}
                  onClick={(p) => {
                    const e = names[p.seriesIndex ?? -1], r = x.topics[p.dataIndex];
                    if (e && r && r.counts[e]) onDrill(entityTopicDrill(e, r.topic), `${e} — ${r.topic}`);
                  }} />
        ) : <ChartState kind="empty" height={220} message={t("an.noTopics")} />}
      </ChartCard>
    </div>
  );
}
