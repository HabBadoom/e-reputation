"use client";

// Tab 4 — crisis & real time: hourly velocity with anomalies (#16), detractors (#17), live feed
// of negative mentions (#18) and the crises detected in the period.
import { useQuery } from "@tanstack/react-query";
import type { EChartsCoreOption } from "echarts/core";
import { useMemo, useRef } from "react";
import { SeverityBadge } from "@/components/intel";
import { MentionDate } from "@/components/mention-date";
import { useI18n } from "@/components/providers";
import { drillQuery, detractorDrill, negativeDrill, topicDrill, velocityDrill, type Drilldown } from "@/lib/analytics/drilldown";
import { toApiQuery, type PageFilters } from "@/lib/analytics/filters";
import { fmtBucket, fmtNumber } from "@/lib/analytics/format";
import type { CrisisTab as Data, DrilldownPage } from "@/lib/analytics/types";
import { api, type Severity } from "@/lib/api";
import { COLORS } from "@/lib/echarts";
import type { MessageKey } from "@/lib/i18n";
import { ChartCard, ChartState } from "./ChartCard";
import { EChart, type EChartHandle } from "./EChart";
import { useOptionLabel } from "./labels";
import { PropagationCard } from "./SpreadCards";

const LIVE_EVERY = 60_000;

export function CrisisTab({ filters, onDrill }: {
  filters: PageFilters;
  onDrill: (d: Drilldown, title: string) => void;
}) {
  const { t, locale, fmtDate } = useI18n();
  const label = useOptionLabel();
  const key = toApiQuery(filters).toString();
  const q = useQuery({
    queryKey: ["analytics", "crisis", key],
    queryFn: () => api.get<Data>(`/analytics/crisis?${key}`),
    placeholderData: (prev) => prev,
    refetchInterval: LIVE_EVERY,
  });
  const liveKey = new URLSearchParams([...toApiQuery(filters), ...drillQuery(negativeDrill()), ["limit", "8"], ["sort", "recent"]]).toString();
  const live = useQuery({
    queryKey: ["analytics", "live", liveKey],
    queryFn: () => api.get<DrilldownPage>(`/analytics/drilldown?${liveKey}`),
    refetchInterval: LIVE_EVERY,
  });
  const x = q.data;
  const r16 = useRef<EChartHandle>(null);

  const velocity = useMemo<EChartsCoreOption | null>(() => {
    if (!x?.velocity.length) return null;
    const tz = x.period.timezone;
    const labels = x.velocity.map((v) => fmtBucket(v.t, "hour", locale, tz));
    const days = x.velocity.map((v) => new Intl.DateTimeFormat(locale, { day: "numeric", month: "short", timeZone: tz }).format(new Date(v.t)));
    const lower = x.velocity.map((v) => Math.max(0, 2 * v.mean - v.upper));
    return {
      grid: { left: 40, right: 16, top: 36, bottom: 44 },
      legend: { top: 0, left: 0, data: [t("an.k.volume"), t("an.band"), t("an.anomaly")] },
      tooltip: { trigger: "axis", formatter: (ps: { dataIndex: number }[]) => {
        const v = x.velocity[ps[0]?.dataIndex ?? 0];
        return `${days[ps[0]?.dataIndex ?? 0]} ${labels[ps[0]?.dataIndex ?? 0]}<br/>${t("an.k.volume")} : ${fmtNumber(v.value, locale)}<br/>`
          + `${t("an.usual")} : ${fmtNumber(v.mean, locale)} (${t("an.threshold")} ${fmtNumber(v.upper, locale)})`
          + (v.anomalous ? `<br/><b>${t("an.anomaly")}</b>` : "");
      } },
      xAxis: { type: "category", data: labels, axisLabel: { interval: 5, hideOverlap: true } },
      yAxis: { type: "value", minInterval: 1 },
      series: [
        { type: "line", stack: "band", name: "_", data: lower, symbol: "none", lineStyle: { opacity: 0 }, silent: true, tooltip: { show: false } },
        { type: "line", stack: "band", name: t("an.band"), data: x.velocity.map((v, i) => Math.max(0, v.upper - lower[i])),
          symbol: "none", lineStyle: { opacity: 0 }, areaStyle: { color: "rgba(107,125,121,0.18)" }, itemStyle: { color: "#c9cfcc" }, silent: true },
        { type: "line", name: t("an.k.volume"), data: x.velocity.map((v) => v.value), smooth: false, symbolSize: 4,
          triggerLineEvent: true, lineStyle: { color: COLORS.brand, width: 2 }, itemStyle: { color: COLORS.brand } },
        { type: "scatter", name: t("an.anomaly"), symbolSize: 11, itemStyle: { color: "#dc2626" },
          data: x.velocity.map((v) => (v.anomalous ? v.value : null)) },
      ],
    };
  }, [x, locale, t]);

  if (q.isLoading) {
    return <div className="space-y-4" aria-busy="true"><ChartState kind="loading" height={320} /><ChartState kind="loading" height={240} /></div>;
  }
  if (q.error || !x) return <ChartState kind="error" height={200} onRetry={() => void q.refetch()} />;

  const hourTitle = (i: number) => `${new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeZone: x.period.timezone }).format(new Date(x.velocity[i].t))} ${fmtBucket(x.velocity[i].t, "hour", locale, x.period.timezone)}`;
  return (
    <div className="space-y-4" aria-busy={q.isFetching}>
      <div className="flex flex-wrap items-center gap-3">
        <span className={`rounded-full px-3 py-1 text-sm font-medium ${x.anomalies ? "bg-signal-neg/10 text-signal-neg" : "bg-paper-sunk text-ink-soft"}`}>
          <span aria-hidden>{x.anomalies ? "▲ " : "● "}</span>{t("an.anomalies", { n: x.anomalies })}
        </span>
        <span className="text-xs text-ink-mute">{t("an.liveEvery")}</span>
      </div>

      <ChartCard title={t("an.c16")} info={t("an.i.c16", { min: x.min_count })} chart={r16} file="velocity-anomalies"
                 data={{ columns: [t("an.col.period"), t("an.k.volume"), t("an.usual"), t("an.threshold"), t("an.anomaly")],
                         rows: x.velocity.map((v, i) => [hourTitle(i), v.value, v.mean, v.upper, v.anomalous ? "✓" : ""]) }}>
        {velocity && x.velocity.some((v) => v.value) ? (
          <EChart ref={r16} option={velocity} height={320} label={t("an.c16")}
                  onClick={(p) => {
                    const v = x.velocity[p.dataIndex];
                    if (v?.value) onDrill(velocityDrill(v), `${t("an.c16")} — ${hourTitle(p.dataIndex)}`);
                  }} />
        ) : <ChartState kind="empty" height={320} />}
      </ChartCard>

      <div className="grid gap-4 lg:grid-cols-2">
        <ChartCard title={t("an.c17")} info={t("an.i.c17")} file="detractors"
                   data={{ columns: [t("an.col.source"), t("an.col.channel"), t("an.s.negative"), t("an.k.volume"), t("an.k.engagement")],
                           rows: x.detractors.map((d) => [d.label, label("channel", d.channel), d.negative, d.total, d.engagement]) }}>
          {x.detractors.length ? (
            <table className="w-full text-sm">
              <thead>
                <tr className="text-xs text-ink-mute">
                  <th scope="col" className="pb-2 text-start font-medium">{t("an.col.source")}</th>
                  <th scope="col" className="pb-2 text-end font-medium">{t("an.s.negative")}</th>
                  <th scope="col" className="pb-2 text-end font-medium">{t("an.k.volume")}</th>
                  <th scope="col" className="pb-2 text-end font-medium">{t("an.k.engagement")}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {x.detractors.map((d) => (
                  <tr key={d.source} className="hover:bg-paper-sunk">
                    <td className="py-1.5">
                      <button type="button" className="text-start hover:underline" onClick={() => onDrill(detractorDrill(d.source), `${t("an.c17")} — ${d.label}`)}>
                        <span dir="auto" className="font-medium">{d.label}</span>
                        <span className="ms-2 text-xs text-ink-mute">{label("channel", d.channel)}</span>
                      </button>
                    </td>
                    <td className="py-1.5 text-end tabular-nums font-semibold text-signal-neg">{fmtNumber(d.negative, locale)}</td>
                    <td className="py-1.5 text-end tabular-nums">{fmtNumber(d.total, locale)}</td>
                    <td className="py-1.5 text-end tabular-nums">{fmtNumber(d.engagement, locale, true)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : <ChartState kind="empty" height={200} message={t("an.noDetractor")} />}
        </ChartCard>

        <ChartCard title={t("an.c18")} info={t("an.i.c18")} file="negative-live">
          {live.data?.items.length ? (
            <>
              <ul className="divide-y divide-line" aria-live="polite">
                {live.data.items.map((m) => (
                  <li key={m.id} className="py-2">
                    <p className="text-xs text-ink-mute">
                      <MentionDate m={m} /> · {label("channel", m.platform ?? (m.connector === "rss" ? "rss" : m.connector === "social" ? "social" : "web"))} · {m.entity_name}
                    </p>
                    <p dir="auto" className="line-clamp-2 text-sm">{m.title || m.original_text}</p>
                  </li>
                ))}
              </ul>
              <button type="button" className="no-print mt-2 text-sm text-brand hover:underline"
                      onClick={() => onDrill(negativeDrill(), t("an.c18"))}>
                {t("an.seeAll", { n: fmtNumber(live.data.total, locale) })}
              </button>
            </>
          ) : <ChartState kind={live.isLoading ? "loading" : "empty"} height={200} message={t("an.noNegative")} />}
        </ChartCard>
      </div>

      <PropagationCard filters={filters} />

      <ChartCard title={t("an.emerging")} info={t("an.i.emerging")} file="emerging-topics"
                 data={{ columns: [t("an.col.topic"), t("an.th.status"), t("an.k.volume"), t("an.th.previous"), t("an.th.negative")],
                         rows: [...(x.themes ?? []).map((e) => [e.label, t(`an.th.${e.status}` as MessageKey), e.count, e.previous, `${e.negative_share} %`]),
                                ...x.emerging.map((e) => [e.topic, e.day, e.count, Math.round(e.expected * 10) / 10, ""])] }}>
        {(x.themes?.length ?? 0) + x.emerging.length ? (
          <ul className="divide-y divide-line text-sm">
            {(x.themes ?? []).map((e) => (
              <li key={`${e.kind}:${e.label}`} className="flex flex-wrap items-center gap-3 py-2">
                <span className={`rounded px-1.5 py-0.5 text-xs ${e.status === "critical" ? "bg-signal-neg/10 text-signal-neg" : "bg-brand-tint text-brand-strong"}`}>
                  {t(`an.th.${e.status}` as MessageKey)}
                </span>
                <button type="button" dir="auto" className="font-medium hover:underline"
                        onClick={() => onDrill(e.drill, `${t("an.emerging")} — ${e.label}`)}>{e.label}</button>
                <span className="text-xs text-ink-mute">{t(`an.th.kind.${e.kind}` as MessageKey)}</span>
                <span className="text-ink-soft">
                  {t(e.status === "critical" ? "an.th.criticalCount" : "an.th.count", { n: e.count, prev: e.previous, neg: e.negative, pct: e.negative_share })}
                </span>
              </li>
            ))}
            {x.emerging.map((e) => (
              <li key={`${e.day}:${e.topic}`} className="flex flex-wrap items-center gap-3 py-2">
                <span className="text-ink-mute tabular-nums">{e.day}</span>
                <button type="button" dir="auto" className="font-medium hover:underline"
                        onClick={() => onDrill(topicDrill(e.topic), `${t("an.emerging")} — ${e.topic}`)}>{e.topic}</button>
                <span className="text-ink-soft">{t("an.emergingCount", { n: e.count, usual: Math.round(e.expected * 10) / 10 })}</span>
              </li>
            ))}
          </ul>
        ) : <p className="text-sm text-ink-mute">{t("an.noEmerging")}</p>}
      </ChartCard>

      <ChartCard title={t("an.crises")} info={t("an.i.crises")} file="crises">
        {(x.detected?.length ?? 0) + x.crises.length ? (
          <ul className="divide-y divide-line text-sm">
            {(x.detected ?? []).map((c, i) => (
              <li key={`d${i}`} className="flex flex-wrap items-center gap-3 py-2">
                <SeverityBadge s={c.severity as Severity} />
                {c.subject ? (
                  <button type="button" dir="auto" className="font-medium hover:underline"
                          onClick={() => onDrill(c.drill, `${t("an.crises")} — ${c.subject}`)}>{t("an.cr.sustained", { subject: c.subject })}</button>
                ) : (
                  <button type="button" className="font-medium hover:underline"
                          onClick={() => onDrill(c.drill, t("an.cr.spike"))}>{t("an.cr.spike")}</button>
                )}
                <span className="tabular-nums text-ink-soft">{c.started === c.ended ? c.started : `${c.started} → ${c.ended}`}</span>
                <span className="text-ink-soft">
                  {t("an.cr.figures", { n: c.negative, pct: c.negative_share, sources: c.sources })}
                  {c.threats > 0 && ` · ${t("an.cr.threats", { n: c.threats })}`}
                </span>
              </li>
            ))}
            {x.crises.map((c) => (
              <li key={c.id} className="flex flex-wrap items-center gap-3 py-2">
                <SeverityBadge s={c.severity as Severity} />
                <span>{fmtDate(c.started_at)}</span>
                <span className="text-ink-soft">{t(`an.crisis.${c.status}` as MessageKey)}</span>
                <span className="text-ink-mute">{t("an.peak", { n: c.peak_negative })}</span>
              </li>
            ))}
          </ul>
        ) : <p className="text-sm text-ink-mute">{t("an.noCrisis")}</p>}
      </ChartCard>
    </div>
  );
}
