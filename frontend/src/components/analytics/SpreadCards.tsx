"use client";

// P9 — where people talk about the brand (wilayas named in the mentions) and how stories
// spread (articles taken up by other sites, first publisher first; most commented posts).
import { useQuery } from "@tanstack/react-query";
import type { EChartsCoreOption } from "echarts/core";
import { useMemo, useRef } from "react";
import { useI18n } from "@/components/providers";
import { wilayaDrill, type Drilldown } from "@/lib/analytics/drilldown";
import { toApiQuery, type PageFilters } from "@/lib/analytics/filters";
import { fmtNumber } from "@/lib/analytics/format";
import type { Geography, Propagation } from "@/lib/analytics/types";
import { api } from "@/lib/api";
import { COLORS } from "@/lib/echarts";
import { ChartCard, ChartState } from "./ChartCard";
import { EChart, type EChartHandle } from "./EChart";
import { useOptionLabel } from "./labels";

const TOP_WILAYAS = 20;

function nssTone(nss: number | null): string {
  if (nss === null) return COLORS.brand;
  return nss <= -20 ? COLORS.negative : nss >= 20 ? COLORS.positive : COLORS.neutral;
}

export function GeographyCard({ filters, onDrill }: { filters: PageFilters; onDrill: (d: Drilldown, title: string) => void }) {
  const { t, locale } = useI18n();
  const ref = useRef<EChartHandle>(null);
  const key = toApiQuery(filters).toString();
  const q = useQuery({ queryKey: ["analytics", "geography", key], queryFn: () => api.get<Geography>(`/analytics/geography?${key}`) });
  const x = q.data;
  const rows = useMemo(() => (x?.wilayas ?? []).slice(0, TOP_WILAYAS), [x]);
  const name = (r: Geography["wilayas"][number]) => (locale === "ar" ? r.name_ar : r.name_fr);
  const option = useMemo<EChartsCoreOption | null>(() => {
    if (!rows.length) return null;
    return {
      grid: { left: 8, right: 48, top: 8, bottom: 8, containLabel: true },
      tooltip: { formatter: (p: { dataIndex: number }) => {
        const r = rows[p.dataIndex];
        return `${r.code} · ${name(r)}<br/>${t("an.k.volume")} : ${fmtNumber(r.count, locale)}<br/>${t("an.k.nss")} : ${r.nss === null ? t("an.reason.sample_too_small") : fmtNumber(r.nss, locale)}`;
      } },
      xAxis: { type: "value", minInterval: 1 },
      yAxis: { type: "category", inverse: true, data: rows.map((r) => `${r.code} ${name(r)}`) },
      series: [{ type: "bar", barMaxWidth: 16, label: { show: true, position: "right", color: COLORS.soft },
                 data: rows.map((r) => ({ value: r.count, itemStyle: { color: nssTone(r.nss), borderRadius: [0, 3, 3, 0] } })) }],
    };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rows, locale, t]);
  return (
    <ChartCard title={t("an.geo")} info={t("an.i.geo")} chart={ref} file="wilayas"
               data={{ columns: ["Code", t("an.col.wilaya"), t("an.k.volume"), t("an.s.positive"), t("an.s.negative"), t("an.k.nss")],
                       rows: (x?.wilayas ?? []).map((r) => [r.code, name(r), r.count, r.positive, r.negative, r.nss]) }}>
      {q.isLoading ? <ChartState kind="loading" height={300} />
        : option && x ? (
          <>
            <EChart ref={ref} option={option} height={Math.max(200, 30 + rows.length * 24)} label={t("an.geo")}
                    onClick={(p) => { const r = rows[p.dataIndex]; if (r) onDrill(wilayaDrill(r.code), `${t("an.geo")} — ${name(r)}`); }} />
            <p className="mt-2 text-xs text-ink-mute">
              {t("an.geoCoverage", { n: fmtNumber(x.located, locale), total: fmtNumber(x.total, locale) })}
            </p>
          </>
        ) : <ChartState kind="empty" height={240} message={t("an.noWilaya")} />}
    </ChartCard>
  );
}

export function PropagationCard({ filters }: { filters: PageFilters }) {
  const { t, locale, fmtDate } = useI18n();
  const label = useOptionLabel();
  const ref = useRef<EChartHandle>(null);
  const key = toApiQuery(filters).toString();
  const q = useQuery({ queryKey: ["analytics", "propagation", key], queryFn: () => api.get<Propagation>(`/analytics/propagation?${key}`) });
  const x = q.data;

  const graph = useMemo<EChartsCoreOption | null>(() => {
    if (!x?.cascades.length) return null;
    const nodes = new Map<string, { name: string; value: number; origin: boolean }>();
    const links: { source: string; target: string }[] = [];
    for (const c of x.cascades) {
      const o = nodes.get(c.origin.label) ?? { name: c.origin.label, value: 0, origin: false };
      o.value += 1 + c.reposts.length;
      o.origin = true;
      nodes.set(c.origin.label, o);
      for (const r of c.reposts) {
        const n = nodes.get(r.label) ?? { name: r.label, value: 0, origin: false };
        n.value += 1;
        nodes.set(r.label, n);
        if (r.label !== c.origin.label) links.push({ source: c.origin.label, target: r.label });
      }
    }
    return {
      tooltip: { formatter: (p: { dataType: string; name: string; data: { source?: string; target?: string } }) =>
        p.dataType === "edge" ? `${p.data.source} → ${p.data.target}` : p.name },
      series: [{
        type: "graph", layout: "force", roam: true, draggable: true, force: { repulsion: 140, edgeLength: [60, 140] },
        edgeSymbol: ["none", "arrow"], edgeSymbolSize: 7, lineStyle: { color: "#b8bfbc", curveness: 0.15 },
        label: { show: true, position: "right", fontSize: 11, color: COLORS.ink },
        data: Array.from(nodes.values()).map((n) => ({
          name: n.name, symbolSize: 10 + Math.min(30, n.value * 4),
          itemStyle: n.origin ? { color: COLORS.negative, borderColor: "#7f1d1d", borderWidth: 2 } : { color: COLORS.info },
        })),
        links,
      }],
    };
  }, [x]);

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <ChartCard title={t("an.spread")} info={t("an.i.spread")} chart={ref} file="propagation"
                 data={{ columns: [t("an.col.story"), t("an.patientZero"), t("an.reposts"), t("an.duration")],
                         rows: (x?.cascades ?? []).map((c) => [c.title || c.url, c.origin.label, c.reposts.map((r) => r.label).join(", "), c.hours_to_last]) }}>
        {q.isLoading ? <ChartState kind="loading" height={300} />
          : graph && x ? (
            <>
              <EChart ref={ref} option={graph} height={300} label={t("an.spread")} />
              <ul className="mt-3 space-y-2 text-sm">
                {x.cascades.map((c) => (
                  <li key={c.id}>
                    <a href={c.url} target="_blank" rel="noopener noreferrer" dir="auto" className="font-medium hover:underline">{c.title || c.url}</a>
                    <p className="text-xs text-ink-mute">
                      <span className="font-semibold text-signal-neg">{t("an.patientZero")} : {c.origin.label}</span>
                      {c.origin.published_at && <> · {fmtDate(c.origin.published_at)}</>}
                      {" · "}{t("an.repostCount", { n: c.reposts.length })}
                      {c.hours_to_last !== null && <> · {t("an.spreadHours", { n: fmtNumber(c.hours_to_last, locale) })}</>}
                    </p>
                  </li>
                ))}
              </ul>
            </>
          ) : <ChartState kind="empty" height={220} message={t("an.noCascade")} />}
      </ChartCard>

      <ChartCard title={t("an.conversations")} info={t("an.i.conversations")} file="conversations"
                 data={{ columns: [t("an.col.source"), t("an.col.channel"), t("an.col.post"), t("an.comments")],
                         rows: (x?.conversations ?? []).map((c) => [c.label, label("channel", c.channel), c.excerpt, c.comments]) }}>
        {x?.conversations.length ? (
          <ul className="divide-y divide-line text-sm">
            {x.conversations.map((c) => (
              <li key={c.id} className="py-2">
                <p className="text-xs text-ink-mute">{label("channel", c.channel)}{c.label ? ` · ${c.label}` : ""}</p>
                <a href={c.url} target="_blank" rel="noopener noreferrer" dir="auto" className="line-clamp-2 hover:underline">{c.excerpt}</a>
                <p className="text-xs font-medium text-ink-soft">{t("an.commentsN", { n: fmtNumber(c.comments, locale) })}</p>
              </li>
            ))}
          </ul>
        ) : <ChartState kind={q.isLoading ? "loading" : "empty"} height={220} message={t("an.noConversation")} />}
      </ChartCard>
    </div>
  );
}
