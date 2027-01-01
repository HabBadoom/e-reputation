"use client";

// Tab 1 — executive view: 5 KPIs, mentions and engagement over time (#1), Presence Score (#2),
// sentiment (#3), NSS (#4), growth contribution by channel (#5). Every number comes from
// GET /analytics/executive; every clickable point opens its mentions.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { EChartsCoreOption } from "echarts/core";
import { useMemo, useRef, useState } from "react";
import { useI18n } from "@/components/providers";
import { ErrorBanner } from "@/components/ui";
import { growthDrill, sentimentDrill, timelineDrill, type Drilldown } from "@/lib/analytics/drilldown";
import { toApiQuery, type PageFilters } from "@/lib/analytics/filters";
import { fmtBucket, fmtNumber, fmtPercent } from "@/lib/analytics/format";
import { SENTIMENTS, type Executive, type SentimentKey } from "@/lib/analytics/types";
import { api } from "@/lib/api";
import { COLORS } from "@/lib/echarts";
import type { MessageKey } from "@/lib/i18n";
import { ChartCard, ChartState } from "./ChartCard";
import { EChart, type EChartHandle } from "./EChart";
import { Insights } from "./Insights";
import { KpiCard } from "./KpiCard";
import { useOptionLabel } from "./labels";

const MAIN = ["positive", "neutral", "negative"] as const;
const SENT_COLOR: Record<SentimentKey, string> = {
  positive: COLORS.positive, neutral: COLORS.neutral, negative: COLORS.negative,
  mixed: COLORS.mixed, uncertain: COLORS.uncertain, unanalysed: COLORS.unanalysed,
};

export function ExecutiveTab({ filters, onDrill }: {
  filters: PageFilters;
  onDrill: (d: Drilldown, title: string) => void;
}) {
  const { t, locale } = useI18n();
  const label = useOptionLabel();
  const key = toApiQuery(filters).toString();
  const q = useQuery({
    queryKey: ["analytics", "executive", key],
    queryFn: () => api.get<Executive>(`/analytics/executive?${key}`),
    placeholderData: (prev) => prev,
  });
  const x = q.data;
  const n = (v: number) => fmtNumber(v, locale);
  const refs = {
    timeline: useRef<EChartHandle>(null), presence: useRef<EChartHandle>(null),
    sentiment: useRef<EChartHandle>(null), nss: useRef<EChartHandle>(null), growth: useRef<EChartHandle>(null),
  };

  const timeline = useMemo<EChartsCoreOption | null>(() => {
    if (!x) return null;
    const { granularity, timezone } = x.period;
    const labels = x.timeline.map((b) => fmtBucket(b.t, granularity, locale, timezone));
    const times = x.timeline.map((b) => Date.parse(b.t));
    const marks = x.events.map((e) => {
      const at = Date.parse(e.t);
      let i = 0;
      while (i + 1 < times.length && times[i + 1] <= at) i++;
      const crisis = e.kind === "crisis";
      return { xAxis: i, lineStyle: { color: crisis ? COLORS.negative : COLORS.info, type: "dashed" },
               label: { formatter: crisis ? t("an.crisisMark") : (e.label ?? ""), color: crisis ? COLORS.negative : COLORS.info } };
    });
    return {
      grid: { left: 48, right: 56, top: 64, bottom: 28 },
      tooltip: { trigger: "axis" },
      legend: { top: 0, left: 0 },
      xAxis: { type: "category", data: labels },
      yAxis: [
        { type: "value", name: t("an.k.volume"), minInterval: 1 },
        { type: "value", name: t("an.k.engagement"), splitLine: { show: false } },
      ],
      series: [
        { type: "bar", name: t("an.k.volume"), data: x.timeline.map((b) => b.volume),
          itemStyle: { color: COLORS.brand, borderRadius: [2, 2, 0, 0] }, barMaxWidth: 28,
          markLine: marks.length ? { symbol: "none", silent: true, data: marks } : undefined },
        { type: "line", name: t("an.k.engagement"), yAxisIndex: 1, smooth: true, symbol: "none",
          data: x.timeline.map((b) => b.engagement), lineStyle: { color: COLORS.info, width: 2 },
          itemStyle: { color: COLORS.info } },
      ],
    };
  }, [x, locale, t]);

  const presence = useMemo<EChartsCoreOption | null>(() => {
    if (!x?.presence.available || x.presence.value === null) return null;
    return {
      series: [{
        type: "gauge", startAngle: 180, endAngle: 0, min: 0, max: 100, radius: "100%", center: ["50%", "78%"],
        progress: { show: true, width: 16, itemStyle: { color: COLORS.brand } },
        axisLine: { lineStyle: { width: 16, color: [[1, COLORS.track]] } },
        pointer: { show: false }, axisTick: { show: false }, splitLine: { show: false }, axisLabel: { show: false },
        title: { show: false },
        detail: { offsetCenter: [0, "-12%"], fontSize: 30, fontWeight: 600, color: COLORS.ink,
                  formatter: (v: number) => fmtNumber(v, locale) },
        data: [{ value: x.presence.value }],
      }],
    };
  }, [x, locale]);

  // The donut shows the three sentiments; mixed, uncertain and not-analysed mentions are
  // reported under it (counted, not drawn).
  const sentTotal = x ? MAIN.reduce((a, k) => a + x.sentiment.counts[k], 0) : 0;
  const sentiment = useMemo<EChartsCoreOption | null>(() => {
    if (!x || !sentTotal) return null;
    return {
      tooltip: { trigger: "item", formatter: "{b} : {c} ({d} %)" },
      graphic: [{ type: "text", left: "center", top: "middle",
                  style: { text: fmtNumber(sentTotal, locale), fontSize: 24, fontWeight: 600, fill: COLORS.ink,
                           textAlign: "center", textVerticalAlign: "middle" } }],
      series: [{ type: "pie", radius: ["56%", "82%"], center: ["50%", "50%"], label: { show: false },
                 avoidLabelOverlap: true, itemStyle: { borderColor: COLORS.paper, borderWidth: 2 },
                 data: MAIN.map((k) => ({ name: label("sentiment", k), value: x.sentiment.counts[k],
                                          itemStyle: { color: SENT_COLOR[k] } })) }],
    };
  }, [x, sentTotal, locale, label]);

  const nss = useMemo<EChartsCoreOption | null>(() => {
    if (!x || x.nss.value === null) return null;
    const v = x.nss.value;
    const lines: Record<string, unknown>[] = [{ xAxis: 0, lineStyle: { color: COLORS.ink, type: "solid" }, label: { show: false } }];
    if (filters.compare && x.nss.previous !== null) {
      lines.push({ xAxis: x.nss.previous, lineStyle: { color: COLORS.mute, type: "dashed" },
                   label: { formatter: t("an.previousShort"), color: COLORS.mute } });
    }
    return {
      grid: { left: 12, right: 12, top: 18, bottom: 22 },
      xAxis: { type: "value", min: -100, max: 100, interval: 50, axisLabel: { fontSize: 11 } },
      yAxis: { type: "category", data: [t("an.k.nss")], show: false },
      tooltip: { show: false },
      series: [{ type: "bar", barWidth: 18, data: [{ value: v, itemStyle: { color: v >= 0 ? COLORS.positive : COLORS.negative } }],
                 showBackground: true, backgroundStyle: { color: COLORS.track },
                 markLine: { symbol: "none", silent: true, data: lines } }],
    };
  }, [x, filters.compare, locale, t]);

  const growthLabel = (k: string) => (k === "previous" ? t("an.previousPeriod") : k === "current" ? t("an.currentPeriod") : label("channel", k));
  const growth = useMemo<EChartsCoreOption | null>(() => {
    if (!x || x.growth.length < 2 || (x.growth[0].value === 0 && x.growth[x.growth.length - 1].value === 0)) return null;
    const steps = x.growth;
    return {
      grid: { left: 48, right: 16, top: 32, bottom: 40 },
      tooltip: { trigger: "item", formatter: (p: { dataIndex: number; seriesIndex: number }) => {
        const s = steps[p.dataIndex];
        return s.key === "previous" || s.key === "current"
          ? `${growthLabel(s.key)}: ${fmtNumber(s.value, locale)}`
          : `${growthLabel(s.key)}: ${s.delta > 0 ? "+" : ""}${fmtNumber(s.delta, locale)}`;
      } },
      xAxis: { type: "category", data: steps.map((s) => growthLabel(s.key)), axisLabel: { interval: 0, rotate: steps.length > 7 ? 30 : 0 } },
      yAxis: { type: "value", minInterval: 1 },
      series: [
        { type: "bar", stack: "w", silent: true, itemStyle: { color: "transparent" }, data: steps.map((s) => s.base),
          tooltip: { show: false } },
        { type: "bar", stack: "w", barMaxWidth: 72, barCategoryGap: "40%",
          data: steps.map((s) => ({ value: s.value, itemStyle: { color: s.key === "previous" || s.key === "current"
            ? COLORS.mute : s.delta > 0 ? COLORS.positive : COLORS.negative } })),
          label: { show: true, position: "top", fontSize: 13, fontWeight: 600, color: COLORS.ink, formatter: (p: { dataIndex: number }) => {
            const s = steps[p.dataIndex];
            return s.key === "previous" || s.key === "current" ? fmtNumber(s.value, locale) : `${s.delta > 0 ? "+" : "−"}${fmtNumber(Math.abs(s.delta), locale)}`;
          } } },
      ],
    };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [x, locale]);

  if (q.isLoading) {
    return (
      <div className="space-y-4" aria-busy="true">
        <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5">
          {[0, 1, 2, 3, 4].map((i) => <ChartState key={i} kind="loading" height={110} />)}
        </div>
        <ChartState kind="loading" height={320} />
      </div>
    );
  }
  if (q.error || !x) {
    return <ChartState kind="error" height={200} onRetry={() => void q.refetch()} />;
  }

  const compare = filters.compare;
  const pct = (v: number) => `${fmtNumber(v, locale)}`;
  return (
    <div className="space-y-4" aria-busy={q.isFetching}>
      <Insights filters={filters} onDrill={onDrill} />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5">
        <KpiCard label={t("an.k.volume")} info={t("an.i.volume")} kpi={x.kpis.volume} display={n} compare={compare} />
        <KpiCard label={t("an.k.reach")} info={t("an.i.reach")} kpi={x.kpis.reach} display={(v) => fmtNumber(v, locale, true)} compare={compare} />
        <KpiCard label={t("an.k.engagement")} info={t("an.i.engagement")} kpi={x.kpis.engagement} display={(v) => fmtNumber(v, locale, true)} compare={compare} />
        <KpiCard label={t("an.k.nss")} info={t("an.i.nss")} kpi={x.kpis.nss} display={(v) => (v > 0 ? `+${pct(v)}` : pct(v))} compare={compare} />
        <KpiCard label={t("an.k.presence")} info={t("an.i.presence")} kpi={x.kpis.presence} display={pct} compare={compare} />
      </div>

      <ChartCard title={t("an.c1")} info={t("an.i.c1")} chart={refs.timeline} file="mentions-timeline"
                 data={{ columns: [t("an.col.period"), t("an.k.volume"), t("an.k.engagement")],
                         rows: x.timeline.map((b) => [fmtBucket(b.t, x.period.granularity, locale, x.period.timezone), b.volume, b.engagement]) }}>
        {x.kpis.volume.value ? (
          <EChart ref={refs.timeline} option={timeline ?? {}} height={320} label={t("an.c1")}
                  onClick={(p) => {
                    const b = x.timeline[p.dataIndex];
                    if (b?.volume) onDrill(timelineDrill(b, x.period.granularity), `${t("an.c1")} — ${fmtBucket(b.t, x.period.granularity, locale, x.period.timezone)}`);
                  }} />
        ) : <ChartState kind="empty" height={320} />}
        <Annotations filters={filters} events={x.events.filter((e) => e.kind === "annotation")} />
      </ChartCard>

      <div className="grid gap-4 lg:grid-cols-3">
        <ChartCard title={t("an.c2")} info={t("an.i.presence")} chart={refs.presence} file="presence-score"
                   data={{ columns: [t("an.col.entity"), t("an.k.presence"), t("an.k.volume"), t("an.k.engagement"), t("an.col.channels"), t("an.k.nss")],
                           rows: x.presence.compared.map((c) => [c.entity, c.score, c.volume, c.engagement, c.channels, c.nss]) }}>
          {presence ? (
            <>
              <EChart ref={refs.presence} option={presence} height={170} label={t("an.c2")} />
              <ul className="mt-2 space-y-1 text-xs">
                {x.presence.compared.map((c) => (
                  <li key={c.entity} className={`flex justify-between ${c.is_brand ? "font-semibold" : "text-ink-soft"}`}>
                    <span dir="auto">{c.entity}</span>
                    <span className="tabular-nums">{c.score === null ? t("an.reason.sample_too_small") : fmtNumber(c.score, locale)}</span>
                  </li>
                ))}
              </ul>
            </>
          ) : <ChartState kind="unavailable" height={200} message={t(`an.reason.${x.presence.reason ?? "sample_too_small"}` as MessageKey)} />}
        </ChartCard>

        <ChartCard title={t("an.c3")} info={t("an.i.c3")} chart={refs.sentiment} file="sentiment"
                   data={{ columns: [t("an.col.sentiment"), t("an.k.volume")], rows: SENTIMENTS.map((k) => [label("sentiment", k), x.sentiment.counts[k]]) }}>
          {sentiment ? (
            <>
              <EChart ref={refs.sentiment} option={sentiment} height={200} label={t("an.c3")}
                      onClick={(p) => {
                        const k = MAIN[p.dataIndex];
                        if (k) onDrill(sentimentDrill(k), `${t("an.c3")} — ${label("sentiment", k)}`);
                      }} />
              <ul className="mt-3 space-y-1.5 text-sm">
                {MAIN.map((k) => (
                  <li key={k}>
                    <button type="button" className="flex w-full items-center gap-2 rounded px-1 py-0.5 text-start hover:bg-paper-sunk"
                            onClick={() => onDrill(sentimentDrill(k), `${t("an.c3")} — ${label("sentiment", k)}`)}>
                      <span className="h-3 w-3 shrink-0 rounded-sm" style={{ background: SENT_COLOR[k] }} aria-hidden />
                      <span className="flex-1">{label("sentiment", k)}</span>
                      <span className="tabular-nums text-ink-soft">{fmtNumber(x.sentiment.counts[k], locale)}</span>
                      <span className="w-12 text-end tabular-nums font-medium">{fmtPercent(x.sentiment.counts[k] / sentTotal, locale)}</span>
                    </button>
                  </li>
                ))}
              </ul>
              {x.sentiment.total > sentTotal && (
                <p className="mt-2 text-xs text-ink-mute">
                  {t("an.sentOthers", {
                    mixed: x.sentiment.counts.mixed + x.sentiment.counts.uncertain,
                    unanalysed: x.sentiment.counts.unanalysed,
                  })}
                </p>
              )}
            </>
          ) : <ChartState kind="empty" height={260} />}
        </ChartCard>

        <ChartCard title={t("an.c4")} info={t("an.i.nss")} chart={refs.nss} file="nss"
                   data={{ columns: ["", t("an.k.nss"), t("an.col.sample")], rows: [
                     [t("an.currentPeriod"), x.nss.value, x.nss.sample], [t("an.previousPeriod"), x.nss.previous, x.nss.previous_sample]] }}>
          {nss && x.nss.value !== null ? (
            <>
              <div className="flex items-end justify-between gap-3">
                <div>
                  <p className={`kpi-num-plain ${x.nss.value >= 0 ? "text-signal-pos" : "text-signal-neg"}`}>
                    {x.nss.value > 0 ? "+" : ""}{fmtNumber(x.nss.value, locale)}
                  </p>
                  <p className="text-xs text-ink-mute">{t("an.currentPeriod")}</p>
                </div>
                {filters.compare && x.nss.previous !== null && (
                  <div className="text-end">
                    <p className="text-lg font-medium tabular-nums text-ink-soft">
                      {x.nss.previous > 0 ? "+" : ""}{fmtNumber(x.nss.previous, locale)}
                    </p>
                    <p className="text-xs text-ink-mute">{t("an.previousPeriod")}</p>
                  </div>
                )}
              </div>
              <EChart ref={refs.nss} option={nss} height={90} label={t("an.c4")} />
              <div dir="ltr" className="flex justify-between text-xs text-ink-mute">
                <span>{t("an.nssNeg")}</span><span>{t("an.nssPos")}</span>
              </div>
              <p className="mt-2 text-xs text-ink-mute">{t("an.sample", { n: fmtNumber(x.nss.sample, locale) })}</p>
            </>
          ) : <ChartState kind="unavailable" height={160}
                          message={t("an.reason.sample_too_small_n", { n: x.nss.sample, min: x.nss.min_sample })} />}
        </ChartCard>
      </div>

      <ChartCard title={t("an.c5")} info={t("an.i.c5")} chart={refs.growth} file="growth-by-channel"
                 data={{ columns: [t("an.col.channel"), t("an.col.change")],
                         rows: x.growth.map((s) => [growthLabel(s.key), s.key === "previous" || s.key === "current" ? s.value : s.delta]) }}>
        {growth ? (
          <EChart ref={refs.growth} option={growth} height={300} label={t("an.c5")}
                  onClick={(p) => {
                    const s = x.growth[p.dataIndex];
                    const d = s ? growthDrill(s) : null;
                    if (d && s) onDrill(d, `${t("an.c5")} — ${growthLabel(s.key)}`);
                  }} />
        ) : <ChartState kind="empty" height={300} />}
      </ChartCard>
    </div>
  );
}

/** Dated annotations ("campaign launch") drawn on the timeline: list, add, delete. */
function Annotations({ filters, events }: { filters: PageFilters; events: Executive["events"] }) {
  const { t, fmtDate } = useI18n();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [day, setDay] = useState(new Date().toISOString().slice(0, 10));
  const [text, setText] = useState("");
  const done = () => void qc.invalidateQueries({ queryKey: ["analytics"] });
  const add = useMutation({
    mutationFn: () => api.post("/analytics/events", {
      occurred_at: new Date(`${day}T12:00:00`).toISOString(), label: text.trim(), brand_id: filters.brand,
    }),
    onSuccess: () => { setText(""); setOpen(false); done(); },
  });
  const del = useMutation({ mutationFn: (id: string) => api.del(`/analytics/events/${id}`), onSuccess: done });
  return (
    <div className="mt-3 border-t border-line pt-3 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs font-medium uppercase tracking-wide text-ink-mute">{t("an.events")}</span>
        {events.map((e) => (
          <span key={e.id} className="flex items-center gap-1 rounded-full bg-sky-50 px-2 py-0.5 text-xs text-sky-800">
            {fmtDate(e.t)} · {e.label}
            <button type="button" className="no-print" aria-label={t("an.deleteEvent", { label: e.label ?? "" })} onClick={() => del.mutate(e.id)}>×</button>
          </span>
        ))}
        {!open && <button type="button" className="no-print text-xs text-brand hover:underline" onClick={() => setOpen(true)}>{t("an.addEvent")}</button>}
      </div>
      {open && (
        <form className="mt-2 flex flex-wrap items-center gap-2" onSubmit={(e) => { e.preventDefault(); if (text.trim()) add.mutate(); }}>
          <input type="date" className="field w-auto py-1" value={day} onChange={(e) => setDay(e.target.value)} aria-label={t("an.d.day")} />
          <input className="field w-64 py-1" maxLength={120} placeholder={t("an.eventLabel")} value={text}
                 onChange={(e) => setText(e.target.value)} aria-label={t("an.eventLabel")} />
          <button type="submit" className="text-sm text-brand hover:underline" disabled={!text.trim() || add.isPending}>{t("common.save")}</button>
          <button type="button" className="text-sm text-ink-mute" onClick={() => setOpen(false)}>{t("common.cancel")}</button>
        </form>
      )}
      <ErrorBanner error={add.error ?? del.error} />
    </div>
  );
}
