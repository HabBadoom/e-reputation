"use client";

// Tab 5 — influence, topics & audience: topic treemap (#20), word cloud (#21), top hashtags and
// emojis (#22), day × hour heatmap (#23), top sources and media (#24), influencers (#25).
import { useQuery } from "@tanstack/react-query";
import type { EChartsCoreOption } from "echarts/core";
import { useMemo, useRef, useState } from "react";
import { useI18n } from "@/components/providers";
import {
  emojiDrill, hashtagDrill, heatDrill, sourceDrill, topicDrill, wordDrill, type Drilldown,
} from "@/lib/analytics/drilldown";
import { toApiQuery, type PageFilters } from "@/lib/analytics/filters";
import { fmtDay, fmtNumber } from "@/lib/analytics/format";
import type { AudienceTab as Data } from "@/lib/analytics/types";
import { api } from "@/lib/api";
import { CATEGORICAL, COLORS } from "@/lib/echarts";
import type { MessageKey } from "@/lib/i18n";
import { ChartCard, ChartState } from "./ChartCard";
import { EChart, type EChartHandle } from "./EChart";
import { useOptionLabel } from "./labels";
import { GeographyCard } from "./SpreadCards";
import { CloudLegend, WordCloud, type CloudItem } from "./WordCloud";

type CloudTab = "words" | "hashtags" | "emojis";

/** NSS −100…+100 → red … grey … green. */
function nssColor(nss: number | null): string {
  if (nss === null) return "#6f7c78";   // too few analysed: neutral, dark enough for white text
  const mix = (a: string, b: string, t: number) => {
    const pa = [1, 3, 5].map((i) => parseInt(a.slice(i, i + 2), 16));
    const pb = [1, 3, 5].map((i) => parseInt(b.slice(i, i + 2), 16));
    return `rgb(${pa.map((v, i) => Math.round(v + (pb[i] - v) * t)).join(",")})`;
  };
  return nss >= 0 ? mix("#9aa6a2", COLORS.positive, Math.min(1, nss / 60)) : mix("#9aa6a2", COLORS.negative, Math.min(1, -nss / 60));
}

export function AudienceTab({ filters, onDrill }: {
  filters: PageFilters;
  onDrill: (d: Drilldown, title: string) => void;
}) {
  const { t, locale } = useI18n();
  const label = useOptionLabel();
  const key = toApiQuery(filters).toString();
  const q = useQuery({
    queryKey: ["analytics", "audience", key],
    queryFn: () => api.get<Data>(`/analytics/audience?${key}`),
    placeholderData: (prev) => prev,
  });
  const x = q.data;
  const r20 = useRef<EChartHandle>(null), r22a = useRef<EChartHandle>(null), r22b = useRef<EChartHandle>(null);
  const r23 = useRef<EChartHandle>(null);
  const n = (v: number) => fmtNumber(v, locale);
  const day = (iso: string) => fmtDay(iso, locale, x?.period.timezone ?? "Africa/Algiers");
  const [cloudTab, setCloudTab] = useState<CloudTab>("words");
  const [trending, setTrending] = useState(false);     // "Tendances": terms used more than before
  const cloud = useMemo<CloudItem[]>(() => {
    if (!x) return [];
    const label = (w: string) => cloudTab === "hashtags" ? `#${w}` : w;
    if (trending) {
      const tr = x.trends?.[cloudTab] ?? [];
      return tr.map((w) => ({ key: w.word, label: label(w.word), count: w.count, previous: w.previous,
                              weight: w.rise, share: w.share, previousShare: w.previous_share,
                              positive: w.positive, neutral: w.neutral, negative: w.negative }));
    }
    const src = cloudTab === "words" ? x.words : cloudTab === "hashtags" ? (x.hashtag_cloud ?? []) : (x.emoji_cloud ?? []);
    return src.map((w) => ({ key: w.word, label: label(w.word), count: w.count,
                             positive: w.positive, neutral: w.neutral, negative: w.negative }));
  }, [x, cloudTab, trending]);
  const cloudWords = { mentions: t("an.cloud.mentions"), share: t("an.cloud.share"),
                       positive: t("an.s.positive"), neutral: t("an.s.neutral"), negative: t("an.s.negative"),
                       previous: t("an.cloud.previous"), isNew: t("an.cloud.new") };
  const days = useMemo(() => [1, 2, 3, 4, 5, 6, 7].map((d) => t(`an.wd.${d}` as MessageKey)), [t]);

  const treemap = useMemo<EChartsCoreOption | null>(() => {
    if (!x?.topics.length) return null;
    return {
      tooltip: { formatter: (p: { dataIndex: number; name: string }) => {
        const c = x.topics.find((k) => k.topic === p.name);
        return c ? `${c.topic}<br/>${t("an.k.volume")} : ${n(c.volume)}<br/>${t("an.k.nss")} : ${c.nss === null ? t("an.reason.sample_too_small") : n(c.nss)}` : p.name;
      } },
      series: [{ type: "treemap", roam: false, nodeClick: false, breadcrumb: { show: false },
                 width: "100%", height: "100%", top: 0, left: 0,
                 // Long topics wrap instead of being cut to "fermet…"; tiny cells keep their tooltip.
                 label: { show: true, formatter: "{b}", color: "#ffffff", fontSize: 12, fontWeight: 600,
                          overflow: "break", lineHeight: 15, padding: 4 },
                 visibleMin: 400,
                 itemStyle: { borderColor: COLORS.paper, borderWidth: 2, gapWidth: 2 },
                 data: x.topics.map((c) => ({ name: c.topic, value: c.volume, itemStyle: { color: nssColor(c.nss) } })) }],
    };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [x, locale, t]);

  const bars = (items: Data["hashtags"], fmt: (k: string) => string, color: string): EChartsCoreOption | null => {
    if (!items.length) return null;
    return {
      grid: { left: 8, right: 48, top: 8, bottom: 8, containLabel: true },
      tooltip: { formatter: (p: { dataIndex: number }) => {
        const e = items[p.dataIndex];
        return `${fmt(e.key)} : ${n(e.count)}<br/>${t("an.avgEngagement")} : ${e.avg_engagement === null ? "—" : n(e.avg_engagement)}`;
      } },
      xAxis: { type: "value", minInterval: 1 },
      yAxis: { type: "category", inverse: true, data: items.map((e) => fmt(e.key)), axisLabel: { fontSize: 13 } },
      series: [{ type: "bar", barMaxWidth: 18, itemStyle: { color, borderRadius: [0, 3, 3, 0] },
                 label: { show: true, position: "right", color: COLORS.soft }, data: items.map((e) => e.count) }],
    };
  };
  const hashtags = useMemo(() => (x ? bars(x.hashtags, (k) => `#${k}`, CATEGORICAL[1]) : null),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [x, locale]);
  const emojis = useMemo(() => (x ? bars(x.emojis, (k) => k, CATEGORICAL[2]) : null),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [x, locale]);

  const heat = useMemo<EChartsCoreOption | null>(() => {
    if (!x?.heatmap.length) return null;
    const max = Math.max(...x.heatmap.map((c) => c.count));
    return {
      grid: { left: 8, right: 16, top: 8, bottom: 56, containLabel: true },
      tooltip: { formatter: (p: { value: [number, number, number] }) => `${days[p.value[1]]} ${String(p.value[0]).padStart(2, "0")}:00 — ${n(p.value[2])}` },
      xAxis: { type: "category", data: Array.from({ length: 24 }, (_, h) => `${h}h`), splitArea: { show: true } },
      yAxis: { type: "category", data: days, inverse: true, splitArea: { show: true } },
      visualMap: { min: 0, max, calculable: false, orient: "horizontal", left: "center", bottom: 0, itemHeight: 120,
                   inRange: { color: [COLORS.track, "#86efac", COLORS.brand] }, text: [t("an.more_"), t("an.less")] },
      series: [{ type: "heatmap", data: x.heatmap.map((c) => [c.hour, c.weekday - 1, c.count]),
                 emphasis: { itemStyle: { borderColor: COLORS.ink, borderWidth: 1 } } }],
    };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [x, days, locale]);

  if (q.isLoading) {
    return <div className="grid gap-4 lg:grid-cols-2" aria-busy="true">
      {[0, 1, 2, 3].map((i) => <ChartState key={i} kind="loading" height={300} />)}
    </div>;
  }
  if (q.error || !x) return <ChartState kind="error" height={200} onRetry={() => void q.refetch()} />;
  if (!x.total) return <ChartState kind="empty" height={200} />;

  return (
    <div className="space-y-4" aria-busy={q.isFetching}>
      <div className="grid gap-4 lg:grid-cols-2">
        <ChartCard title={t("an.c20")} info={t("an.i.c20")} chart={r20} file="topics-treemap"
                   data={{ columns: [t("an.col.topic"), t("an.k.volume"), t("an.s.positive"), t("an.s.negative"), t("an.k.nss")],
                           rows: x.topics.map((c) => [c.topic, c.volume, c.positive, c.negative, c.nss]) }}>
          {treemap ? (
            <EChart ref={r20} option={treemap} height={320} label={t("an.c20")}
                    onClick={(p) => { if (p.name) onDrill(topicDrill(p.name), `${t("an.c20")} — ${p.name}`); }} />
          ) : <ChartState kind="empty" height={320} message={t("an.noTopics")} />}
        </ChartCard>

        <ChartCard title={t("an.c21")} info={t("an.i.c21")} file={`word-cloud-${cloudTab}`}
                   data={{ columns: [cloudTab === "words" ? t("an.col.word") : cloudTab === "hashtags" ? "#" : "Emoji",
                                     t("an.k.volume"), ...(trending ? [t("an.cloud.previous")] : []),
                                     t("an.s.positive"), t("an.s.neutral"), t("an.s.negative")],
                           rows: cloud.map((w) => [w.label, w.count, ...(trending ? [w.previous ?? 0] : []),
                                                   w.positive, w.neutral, w.negative]) }}>
          <div className="mb-2 flex flex-wrap items-center justify-center gap-2 text-sm">
          <div role="group" aria-label={t("an.cloud.mode")} className="flex rounded-full border border-line p-0.5">
            {[false, true].map((tr) => (
              <button key={String(tr)} type="button" aria-pressed={trending === tr} onClick={() => setTrending(tr)}
                      className={`rounded-full px-3 py-1 ${trending === tr ? "bg-volt font-medium text-volt-ink" : "text-ink-soft hover:bg-paper-sunk"}`}>
                {tr ? `▲ ${t("an.cloud.trends")}` : t("an.cloud.frequency")}
              </button>
            ))}
          </div>
          <div role="tablist" aria-label={t("an.c21")} className="flex justify-center gap-1">
            {(["words", "hashtags", "emojis"] as CloudTab[]).map((k) => (
              <button key={k} type="button" role="tab" aria-selected={cloudTab === k}
                      onClick={() => setCloudTab(k)}
                      className={`rounded-full px-3 py-1 ${cloudTab === k ? "bg-volt font-medium text-volt-ink" : "text-ink-soft hover:bg-paper-sunk"}`}>
                {t(`an.cloud.${k}` as MessageKey)}
              </button>
            ))}
          </div>
          </div>
          {cloud.length ? (
            <>
              <WordCloud items={cloud} total={trending ? x.trends?.total ?? 0 : x.total} height={340} label={t("an.c21")} fmt={n} words={cloudWords}
                         onPick={(w) => onDrill(cloudTab === "words" ? wordDrill(w.key) : cloudTab === "hashtags" ? hashtagDrill(w.key) : emojiDrill(w.key),
                                                `${t("an.c21")} — ${w.label}`)} />
              <CloudLegend words={cloudWords} />
              {trending && x.trends?.start && x.trends.end && x.trends.previous_start && (
                <p className="mt-2 text-center text-xs text-ink-mute">
                  {t("an.cloud.compared", { a: day(x.trends.start), b: day(x.trends.end), c: day(x.trends.previous_start) })}
                </p>
              )}
            </>
          ) : <ChartState kind="empty" height={340}
                          message={trending ? (x.trends?.comparable ? t("an.cloud.noRise") : t("an.cloud.noHistory"))
                            : cloudTab === "hashtags" ? t("an.noHashtag") : cloudTab === "emojis" ? t("an.noEmoji") : undefined} />}
        </ChartCard>

        <ChartCard title={t("an.c22a")} info={t("an.i.c22")} chart={r22a} file="top-hashtags"
                   data={{ columns: ["#", t("an.k.volume"), t("an.avgEngagement")], rows: x.hashtags.map((h) => [`#${h.key}`, h.count, h.avg_engagement]) }}>
          {hashtags ? (
            <EChart ref={r22a} option={hashtags} height={Math.max(180, 30 + x.hashtags.length * 28)} label={t("an.c22a")}
                    onClick={(p) => { const h = x.hashtags[p.dataIndex]; if (h) onDrill(hashtagDrill(h.key), `#${h.key}`); }} />
          ) : <ChartState kind="empty" height={200} message={t("an.noHashtag")} />}
        </ChartCard>

        <ChartCard title={t("an.c22b")} info={t("an.i.c22")} chart={r22b} file="top-emojis"
                   data={{ columns: ["Emoji", t("an.k.volume"), t("an.avgEngagement")], rows: x.emojis.map((h) => [h.key, h.count, h.avg_engagement]) }}>
          {emojis ? (
            <EChart ref={r22b} option={emojis} height={Math.max(180, 30 + x.emojis.length * 28)} label={t("an.c22b")}
                    onClick={(p) => { const h = x.emojis[p.dataIndex]; if (h) onDrill(emojiDrill(h.key), `${t("an.c22b")} — ${h.key}`); }} />
          ) : <ChartState kind="empty" height={200} message={t("an.noEmoji")} />}
        </ChartCard>
      </div>

      <ChartCard title={t("an.c23")} info={t("an.i.c23")} chart={r23} file="day-hour-heatmap"
                 data={{ columns: [t("an.d.weekday"), t("an.d.hour"), t("an.k.volume")],
                         rows: x.heatmap.map((c) => [days[c.weekday - 1], c.hour, c.count]) }}>
        {heat ? (
          <EChart ref={r23} option={heat} height={320} label={t("an.c23")}
                  onClick={(p) => {
                    const v = (p.data as { value?: number[] } | number[] | undefined);
                    const arr = Array.isArray(v) ? v : v?.value;
                    if (arr && arr[2]) onDrill(heatDrill(arr[1] + 1, arr[0]), `${days[arr[1]]} ${String(arr[0]).padStart(2, "0")}:00`);
                  }} />
        ) : <ChartState kind="empty" height={320} />}
      </ChartCard>

      <GeographyCard filters={filters} onDrill={onDrill} />

      <div className="grid gap-4 lg:grid-cols-2">
        <ChartCard title={t("an.c24")} info={t("an.i.c24")} file="top-sources"
                   data={{ columns: [t("an.col.source"), t("an.col.channel"), t("an.k.volume"), t("an.k.engagement"), t("an.k.nss")],
                           rows: x.sources.map((s) => [s.label, label("channel", s.channel), s.volume, s.engagement, s.nss]) }}>
          {x.sources.length ? (
            <table className="w-full text-sm">
              <thead>
                <tr className="text-xs text-ink-mute">
                  <th scope="col" className="pb-2 text-start font-medium">{t("an.col.source")}</th>
                  <th scope="col" className="pb-2 text-end font-medium">{t("an.k.volume")}</th>
                  <th scope="col" className="pb-2 text-end font-medium">{t("an.k.engagement")}</th>
                  <th scope="col" className="pb-2 text-end font-medium">{t("an.k.nss")}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {x.sources.map((s) => (
                  <tr key={s.source} className="hover:bg-paper-sunk">
                    <td className="py-1.5">
                      <button type="button" className="text-start hover:underline" onClick={() => onDrill(sourceDrill(s.source), `${t("an.c24")} — ${s.label}`)}>
                        <span dir="auto" className="font-medium">{s.label}</span>
                        <span className="ms-2 text-xs text-ink-mute">{label("channel", s.channel)}</span>
                      </button>
                    </td>
                    <td className="py-1.5 text-end tabular-nums">{n(s.volume)}</td>
                    <td className="py-1.5 text-end tabular-nums">{fmtNumber(s.engagement, locale, true)}</td>
                    <td className={`py-1.5 text-end tabular-nums ${s.nss === null ? "text-ink-mute" : s.nss >= 0 ? "text-signal-pos" : "text-signal-neg"}`}>
                      {s.nss === null ? "—" : `${s.nss > 0 ? "+" : ""}${n(s.nss)}`}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : <ChartState kind="empty" height={200} />}
        </ChartCard>

        <ChartCard title={t("an.c25")} info={t("an.i.c25")} file="influencers"
                   data={{ columns: [t("an.col.person"), t("an.col.channel"), t("an.col.messages"), t("an.col.reactions"), t("an.followers"), t("an.col.tone")],
                           rows: x.influencers.map((i) => [i.label, label("channel", i.channel), i.mentions, i.engagement, i.followers, i.sentiment === "none" ? null : label("sentiment", i.sentiment)]) }}>
          {x.influencers.length ? (
            <table className="w-full text-sm">
              <thead>
                <tr className="text-xs text-ink-mute">
                  <th scope="col" className="pb-2 text-start font-medium">{t("an.col.person")}</th>
                  <th scope="col" className="pb-2 text-end font-medium">{t("an.col.messages")}</th>
                  <th scope="col" className="pb-2 text-end font-medium">{t("an.col.reactions")}</th>
                  <th scope="col" className="pb-2 text-end font-medium">{t("an.col.tone")}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {x.influencers.slice(0, 15).map((i) => (
                  <tr key={`${i.channel}:${i.source}`} className="hover:bg-paper-sunk">
                    <td className="py-1.5">
                      <button type="button" className="text-start hover:underline" onClick={() => onDrill(sourceDrill(i.source), `${t("an.c25")} — ${i.label}`)}>
                        <span dir="auto" className="font-medium">{i.label}</span>
                        <span className="ms-2 text-xs text-ink-mute">
                          {label("channel", i.channel)}{i.followers ? ` · ${fmtNumber(i.followers, locale, true)} ${t("an.followers").toLowerCase()}` : ""}
                        </span>
                      </button>
                    </td>
                    <td className="py-1.5 text-end tabular-nums">{n(i.mentions)}</td>
                    <td className="py-1.5 text-end tabular-nums">{fmtNumber(i.engagement, locale, true)}</td>
                    <td className={`py-1.5 text-end ${i.sentiment === "positive" ? "text-signal-pos" : i.sentiment === "negative" ? "text-signal-neg" : "text-ink-mute"}`}>
                      {i.sentiment === "none" ? "—" : label("sentiment", i.sentiment)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : <ChartState kind="empty" height={200} message={t("an.noInfluencer")} />}
        </ChartCard>
      </div>
    </div>
  );
}
