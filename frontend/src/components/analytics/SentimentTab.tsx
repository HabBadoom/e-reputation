"use client";

// Tab 2 — sentiment & emotions: sentiment by channel (#6), over time (#7), emotions (#8),
// intents (#9), Sankey channel → topic → sentiment (#10). Positive, neutral and negative are
// drawn; mixed, uncertain and not-analysed mentions are counted and reported, not drawn.
import { useQuery } from "@tanstack/react-query";
import type { EChartsCoreOption } from "echarts/core";
import { useMemo, useRef } from "react";
import { useI18n } from "@/components/providers";
import {
  channelSentimentDrill, emotionDrill, intentDrill, sankeyDrill, timelineSentimentDrill, type Drilldown,
} from "@/lib/analytics/drilldown";
import { toApiQuery, type PageFilters } from "@/lib/analytics/filters";
import { fmtBucket, fmtNumber, fmtPercent } from "@/lib/analytics/format";
import type { Share, SentimentTab as Data } from "@/lib/analytics/types";
import { api } from "@/lib/api";
import { CATEGORICAL, COLORS } from "@/lib/echarts";
import { ChartCard, ChartState } from "./ChartCard";
import { EChart, type EChartHandle } from "./EChart";
import { useOptionLabel } from "./labels";

const MAIN = ["positive", "neutral", "negative"] as const;
const COLOR: Record<(typeof MAIN)[number], string> = {
  positive: COLORS.positive, neutral: COLORS.neutral, negative: COLORS.negative,
};

export function SentimentTab({ filters, onDrill }: {
  filters: PageFilters;
  onDrill: (d: Drilldown, title: string) => void;
}) {
  const { t, locale } = useI18n();
  const label = useOptionLabel();
  const key = toApiQuery(filters).toString();
  const q = useQuery({
    queryKey: ["analytics", "sentiment", key],
    queryFn: () => api.get<Data>(`/analytics/sentiment?${key}`),
    placeholderData: (prev) => prev,
  });
  const x = q.data;
  const r6 = useRef<EChartHandle>(null), r7 = useRef<EChartHandle>(null), r8 = useRef<EChartHandle>(null);
  const r9 = useRef<EChartHandle>(null), r10 = useRef<EChartHandle>(null);

  const channels = useMemo(() => (x ? x.by_channel.filter((r) => r.positive + r.neutral + r.negative > 0) : []), [x]);

  const byChannel = useMemo<EChartsCoreOption | null>(() => {
    if (!channels.length) return null;
    const share = (n: number, r: (typeof channels)[number]) => {
      const tot = r.positive + r.neutral + r.negative;
      return tot ? Math.round((n / tot) * 1000) / 10 : 0;
    };
    return {
      grid: { left: 8, right: 24, top: 36, bottom: 8, containLabel: true },
      legend: { top: 0, left: 0, data: MAIN.map((s) => label("sentiment", s)) },
      tooltip: { trigger: "item", formatter: (p: { seriesIndex: number; dataIndex: number }) => {
        const r = channels[p.dataIndex], s = MAIN[p.seriesIndex];
        return `${label("channel", r.channel)} · ${label("sentiment", s)} : ${fmtNumber(r[s], locale)} (${share(r[s], r)} %)`;
      } },
      xAxis: { type: "value", max: 100, axisLabel: { formatter: "{value} %" } },
      yAxis: { type: "category", inverse: true, data: channels.map((r) => label("channel", r.channel)) },
      series: MAIN.map((s) => ({
        type: "bar", stack: "s", name: label("sentiment", s), barMaxWidth: 26, itemStyle: { color: COLOR[s] },
        label: { show: true, color: "#ffffff", fontSize: 11, formatter: (p: { value: number }) => (p.value >= 8 ? `${p.value} %` : "") },
        data: channels.map((r) => share(r[s], r)),
      })),
    };
  }, [channels, label, locale]);

  const overTime = useMemo<EChartsCoreOption | null>(() => {
    if (!x || !x.timeline.some((b) => b.positive + b.neutral + b.negative)) return null;
    const { granularity, timezone } = x.period;
    return {
      grid: { left: 40, right: 16, top: 36, bottom: 28 },
      legend: { top: 0, left: 0 },
      tooltip: { trigger: "axis" },
      xAxis: { type: "category", boundaryGap: false, data: x.timeline.map((b) => fmtBucket(b.t, granularity, locale, timezone)) },
      yAxis: { type: "value", minInterval: 1 },
      series: MAIN.map((s) => ({
        type: "line", stack: "t", name: label("sentiment", s), smooth: true, symbolSize: 5, triggerLineEvent: true,
        areaStyle: { opacity: 0.75 }, lineStyle: { width: 1 }, itemStyle: { color: COLOR[s] },
        data: x.timeline.map((b) => b[s]),
      })),
    };
  }, [x, label, locale]);

  const bars = (items: Share[], name: (k: string) => string, color: string): EChartsCoreOption | null => {
    if (!items.length) return null;
    return {
      grid: { left: 8, right: 64, top: 8, bottom: 8, containLabel: true },
      tooltip: { trigger: "item", formatter: (p: { dataIndex: number }) => {
        const e = items[p.dataIndex];
        return `${name(e.key)} : ${fmtNumber(e.count, locale)} (${fmtPercent(e.share, locale)})`;
      } },
      xAxis: { type: "value", minInterval: 1 },
      yAxis: { type: "category", inverse: true, data: items.map((e) => name(e.key)) },
      series: [{ type: "bar", barMaxWidth: 20, itemStyle: { color, borderRadius: [0, 3, 3, 0] },
                 label: { show: true, position: "right", color: COLORS.soft,
                          formatter: (p: { dataIndex: number }) => `${fmtPercent(items[p.dataIndex].share, locale)} · ${fmtNumber(items[p.dataIndex].count, locale)}` },
                 data: items.map((e) => e.count) }],
    };
  };
  const emotions = useMemo(() => (x ? bars(x.emotions, (k) => label("emotion", k), CATEGORICAL[3]) : null),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [x, label, locale]);
  const intents = useMemo(() => (x ? bars(x.intents, (k) => label("intent", k), CATEGORICAL[1]) : null),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [x, label, locale]);

  const nodeLabel = (id: string) => {
    const i = id.indexOf(":");
    const level = id.slice(0, i), k = id.slice(i + 1);
    return level === "topic" ? k : label(level, k);
  };
  const sankey = useMemo<EChartsCoreOption | null>(() => {
    if (!x || !x.sankey_links.length) return null;
    const ids = Array.from(new Set(x.sankey_links.flatMap((l) => [l.source, l.target])));
    const color = (id: string) => {
      if (id.startsWith("sentiment:")) return COLOR[id.slice(10) as (typeof MAIN)[number]] ?? COLORS.mute;
      if (id.startsWith("topic:")) return COLORS.info;
      return COLORS.brand;
    };
    return {
      tooltip: { trigger: "item" },
      series: [{
        type: "sankey", left: 8, right: 120, top: 8, bottom: 8, nodeGap: 10, nodeWidth: 14, draggable: false,
        emphasis: { focus: "adjacency" },
        label: { color: COLORS.ink, fontSize: 12, formatter: (p: { name: string }) => nodeLabel(p.name) },
        lineStyle: { color: "gradient", opacity: 0.35, curveness: 0.5 },
        data: ids.map((id) => ({ name: id, itemStyle: { color: color(id) } })),
        links: x.sankey_links.map((l) => ({ source: l.source, target: l.target, value: l.value })),
        tooltip: { formatter: (p: { dataType: string; name: string; data: { source?: string; target?: string; value?: number } }) =>
          p.dataType === "edge" && p.data.source && p.data.target
            ? `${nodeLabel(p.data.source)} → ${nodeLabel(p.data.target)} : ${fmtNumber(p.data.value ?? 0, locale)}`
            : nodeLabel(p.name) },
      }],
    };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [x, label, locale]);

  if (q.isLoading) {
    return <div className="grid gap-4 lg:grid-cols-2" aria-busy="true">
      {[0, 1, 2, 3].map((i) => <ChartState key={i} kind="loading" height={300} />)}
    </div>;
  }
  if (q.error || !x) return <ChartState kind="error" height={200} onRetry={() => void q.refetch()} />;
  if (!x.total) return <ChartState kind="empty" height={200} />;

  const sentName = (s: string) => label("sentiment", s);
  return (
    <div className="space-y-4" aria-busy={q.isFetching}>
      <p className="text-sm text-ink-soft">
        {t("an.analysedOf", { n: fmtNumber(x.analysed - x.others.mixed - x.others.uncertain, locale), total: fmtNumber(x.total, locale) })}{" "}
        {t("an.sentOthers", { mixed: x.others.mixed + x.others.uncertain, unanalysed: x.others.unanalysed })}
      </p>

      <ChartCard title={t("an.c7")} info={t("an.i.c7")} chart={r7} file="sentiment-over-time"
                 data={{ columns: [t("an.col.period"), ...MAIN.map(sentName)],
                         rows: x.timeline.map((b) => [fmtBucket(b.t, x.period.granularity, locale, x.period.timezone), b.positive, b.neutral, b.negative]) }}>
        {overTime ? (
          <EChart ref={r7} option={overTime} height={300} label={t("an.c7")}
                  onClick={(p) => {
                    const b = x.timeline[p.dataIndex], s = MAIN[p.seriesIndex ?? -1];
                    if (b && s && b[s]) onDrill(timelineSentimentDrill(b, x.period.granularity, s),
                      `${t("an.c7")} — ${sentName(s)}, ${fmtBucket(b.t, x.period.granularity, locale, x.period.timezone)}`);
                  }} />
        ) : <ChartState kind="empty" height={300} />}
      </ChartCard>

      <div className="grid gap-4 lg:grid-cols-2">
        <ChartCard title={t("an.c6")} info={t("an.i.c6")} chart={r6} file="sentiment-by-channel"
                   data={{ columns: [t("an.col.channel"), ...MAIN.map(sentName), t("an.col.others")],
                           rows: x.by_channel.map((r) => [label("channel", r.channel), r.positive, r.neutral, r.negative, r.other]) }}>
          {byChannel ? (
            <EChart ref={r6} option={byChannel} height={Math.max(180, 60 + channels.length * 40)} label={t("an.c6")}
                    onClick={(p) => {
                      const r = channels[p.dataIndex], s = MAIN[p.seriesIndex ?? -1];
                      if (r && s && r[s]) onDrill(channelSentimentDrill(r.channel, s), `${label("channel", r.channel)} — ${sentName(s)}`);
                    }} />
          ) : <ChartState kind="empty" height={220} />}
        </ChartCard>

        <ChartCard title={t("an.c8")} info={t("an.i.c8")} chart={r8} file="emotions"
                   data={{ columns: [t("an.col.emotion"), t("an.k.volume"), t("an.col.share")],
                           rows: x.emotions.map((e) => [label("emotion", e.key), e.count, fmtPercent(e.share, locale, 1)]) }}>
          {emotions ? (
            <EChart ref={r8} option={emotions} height={Math.max(180, 30 + x.emotions.length * 30)} label={t("an.c8")}
                    onClick={(p) => {
                      const e = x.emotions[p.dataIndex];
                      if (e) onDrill(emotionDrill(e.key), `${t("an.c8")} — ${label("emotion", e.key)}`);
                    }} />
          ) : <ChartState kind="empty" height={220} message={t("an.noEmotion")} />}
        </ChartCard>

        <ChartCard title={t("an.c9")} info={t("an.i.c9")} chart={r9} file="intents"
                   data={{ columns: [t("an.col.intent"), t("an.k.volume"), t("an.col.share")],
                           rows: x.intents.map((e) => [label("intent", e.key), e.count, fmtPercent(e.share, locale, 1)]) }}>
          {intents ? (
            <EChart ref={r9} option={intents} height={Math.max(180, 30 + x.intents.length * 30)} label={t("an.c9")}
                    onClick={(p) => {
                      const e = x.intents[p.dataIndex];
                      if (e) onDrill(intentDrill(e.key), `${t("an.c9")} — ${label("intent", e.key)}`);
                    }} />
          ) : <ChartState kind="empty" height={220} message={t("an.noIntent")} />}
        </ChartCard>

        <ChartCard title={t("an.c10")} info={t("an.i.c10")} chart={r10} file="channel-topic-sentiment"
                   data={{ columns: [t("an.col.from"), t("an.col.to"), t("an.k.volume")],
                           rows: x.sankey_links.map((l) => [nodeLabel(l.source), nodeLabel(l.target), l.value]) }}>
          {sankey ? (
            <>
              <EChart ref={r10} option={sankey} height={360} label={t("an.c10")}
                      onClick={(p) => {
                        const d = p.dataType === "edge" ? sankeyDrill(p.data as { source?: string; target?: string })
                          : sankeyDrill({ id: p.name });
                        if (d) onDrill(d, `${t("an.c10")} — ${p.dataType === "edge"
                          ? `${nodeLabel((p.data as { source: string }).source)} → ${nodeLabel((p.data as { target: string }).target)}`
                          : nodeLabel(p.name)}`);
                      }} />
              {x.topics_total > x.topics_shown && (
                <p className="mt-2 text-xs text-ink-mute">{t("an.topicsShown", { n: x.topics_shown, total: x.topics_total })}</p>
              )}
            </>
          ) : <ChartState kind="empty" height={300} message={t("an.noTopics")} />}
        </ChartCard>
      </div>
    </div>
  );
}
