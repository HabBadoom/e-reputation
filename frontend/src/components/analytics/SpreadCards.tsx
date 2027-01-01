"use client";

// P9 — where people talk about the brand (wilayas named in the mentions) and how stories
// spread (first publication, relays in order, public response; most commented posts).
import { useQuery } from "@tanstack/react-query";
import type { EChartsCoreOption } from "echarts/core";
import { useMemo, useRef, useState } from "react";
import { useI18n } from "@/components/providers";
import { wilayaDrill, type Drilldown } from "@/lib/analytics/drilldown";
import { toApiQuery, type PageFilters } from "@/lib/analytics/filters";
import { fmtNumber } from "@/lib/analytics/format";
import { hasPublic, lines, steps, type Cascade } from "@/lib/analytics/spread";
import type { Geography, Propagation, Spread } from "@/lib/analytics/types";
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
  const { t, locale } = useI18n();
  const label = useOptionLabel();
  const key = toApiQuery(filters).toString();
  const q = useQuery({ queryKey: ["analytics", "propagation", key], queryFn: () => api.get<Propagation>(`/analytics/propagation?${key}`) });
  const x = q.data;
  return (
    <div className="space-y-4">
      <StoryCard stories={x?.cascades ?? []} loading={q.isLoading} error={!!q.error} />
      <ChartCard title={t("an.conversations")} info={t("an.i.conversations")} file="conversations"
                 data={{ columns: [t("an.col.source"), t("an.col.channel"), t("an.col.post"), t("an.comments")],
                         rows: (x?.conversations ?? []).map((c) => [c.label, label("channel", c.channel), c.excerpt || c.url, c.comments]) }}>
        {x?.conversations.length ? (
          <ol className="divide-y divide-line text-sm">
            {x.conversations.map((c) => {
              const words = c.excerpt || t("an.postUnseen");
              return (
                <li key={c.id} className="flex items-start justify-between gap-4 py-2">
                  <div className="min-w-0">
                    <p className="text-xs text-ink-mute">{label("channel", c.channel)}{c.label ? <> · <bdi>{c.label}</bdi></> : null}</p>
                    {c.url
                      ? <a href={c.url} target="_blank" rel="noopener noreferrer nofollow ugc" dir="auto" className="line-clamp-2 hover:underline">{words}</a>
                      : <p dir="auto" className="line-clamp-2">{words}</p>}
                  </div>
                  <p className="shrink-0 font-semibold tabular-nums">{t("an.commentsN", { n: fmtNumber(c.comments, locale) })}</p>
                </li>
              );
            })}
          </ol>
        ) : <ChartState kind={q.isLoading ? "loading" : q.error ? "error" : "empty"} height={200} message={q.error ? undefined : t("an.noConversation")} />}
      </ChartCard>
    </div>
  );
}

/** The whole chain of one story, chosen in a list: who published first, who relayed it and
 *  when, and what the public did with each publication. */
function StoryCard({ stories, loading, error }: { stories: Cascade[]; loading: boolean; error: boolean }) {
  const { t, locale, fmtDate } = useI18n();
  const label = useOptionLabel();
  const ref = useRef<EChartHandle>(null);
  const [picked, setPicked] = useState<string | null>(null);
  const c = stories.find((s) => s.id === picked) ?? stories[0];
  const n = (v: number) => fmtNumber(v, locale, true);

  const response = (s: Spread) => [
    s.comments && t("an.commentsN", { n: n(s.comments) }),
    s.reactions && t("an.reactionsN", { n: n(s.reactions) }),
    s.shares && t("an.sharesN", { n: n(s.shares) }),
  ].filter(Boolean).join(" · ");
  const delay = (s: Spread) => (s.hours < 1 ? t("an.within1h") : s.hours < 48 ? t("an.plusHours", { n: n(Math.round(s.hours)) }) : t("an.plusDays", { n: n(Math.round(s.hours / 24)) }));

  const tree = useMemo<EChartsCoreOption | null>(() => {
    if (!c) return null;
    const short = (s: string) => (s.length > 26 ? `${s.slice(0, 25)}…` : s);
    const publicOf = (s: Spread) => (hasPublic(s)
      ? [{ name: response(s), tip: response(s), symbolSize: 8, itemStyle: { color: COLORS.positive } }] : []);
    const root = {
      name: short(c.origin.label), tip: `${t("an.patientZero")} : ${c.origin.label} (${label("channel", c.origin.channel)})`,
      symbolSize: 20, itemStyle: { color: COLORS.negative }, label: { position: "top", distance: 8, align: "center", fontWeight: "bold" },
      children: [
        ...publicOf(c.origin),
        ...steps(c).map((s) => ({
          name: t(`an.step.${s.key}`), tip: `${t(`an.step.${s.key}`)} : ${s.relays.length}`, symbol: "roundRect", symbolSize: 12,
          itemStyle: { color: COLORS.mute }, label: { position: "top", distance: 6, align: "center" },
          children: s.relays.map((r) => ({
            name: `${short(r.label)}  ${delay(r)}`, tip: `${r.label} (${label("channel", r.channel)})<br/>${delay(r)} · ${t(r.same_text ? "an.sameText" : "an.closeText")}`,
            symbolSize: 12, itemStyle: { color: COLORS.info }, lineStyle: { type: r.same_text ? "solid" : "dashed" },
            children: publicOf(r),
            // A name with an answer after it sits above its dot; the others, all at the end of
            // their line, have the room on the right.
            ...(hasPublic(r) ? { label: { position: "top", distance: 5, align: "center" } } : {}),
          })),
        })),
      ],
    };
    return {
      tooltip: { formatter: (p: { data: { tip?: string; name: string } }) => p.data.tip ?? p.data.name },
      series: [{
        type: "tree", data: [root], orient: "LR", left: 90, right: [c.origin, ...c.reposts].some(hasPublic) ? 300 : 200, top: 28, bottom: 16, initialTreeDepth: -1,
        expandAndCollapse: false, symbol: "circle", lineStyle: { color: "#9aa6a2", width: 1.5, curveness: 0.5 },
        label: { color: COLORS.ink, fontSize: 11 }, leaves: { label: { position: "right", align: "left" } },
      }],
    };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [c, locale, t, label]);

  const rows = c ? [c.origin, ...c.reposts] : [];
  return (
    <ChartCard title={t("an.spread")} info={t("an.i.spread")} chart={ref} file="propagation"
               data={{ columns: [t("an.col.story"), t("an.col.source"), t("an.col.channel"), t("an.col.date"), t("an.col.hours"), t("an.comments"), t("an.col.reactions"), t("an.col.shares")],
                       rows: stories.flatMap((s) => [s.origin, ...s.reposts].map((r) => [s.title || s.url, r.label, label("channel", r.channel), r.published_at, r.hours, r.comments, r.reactions, r.shares])) }}>
      {!c || !tree ? <ChartState kind={loading ? "loading" : error ? "error" : "empty"} height={260} message={error ? undefined : t("an.noCascade")} /> : (
        <div className="space-y-4">
          {stories.length > 1 && (
            <label className="no-print block"><span className="label">{t("an.pickStory", { n: stories.length })}</span>
              <select className="field" value={c.id} dir="auto" onChange={(e) => setPicked(e.target.value)}>
                {stories.map((s) => <option key={s.id} value={s.id}>{`${(s.title || s.origin.label).slice(0, 90)} (${t("an.relaysN", { n: s.reposts.length })})`}</option>)}
              </select></label>
          )}
          <div>
            {c.url
              ? <a href={c.url} target="_blank" rel="noopener noreferrer nofollow ugc" dir="auto" className="font-medium hover:underline">{c.title || c.url}</a>
              : <p dir="auto" className="font-medium">{c.title}</p>}
            <p className="mt-1 text-sm text-ink-soft">
              {t("an.relaysN", { n: c.reposts.length })}
              {c.reposts.length > 0 && <> · {t("an.spreadHours", { n: fmtNumber(c.hours_to_last, locale) })}</>}
              {c.public > 0 && <> · {t("an.publicN", { n: n(c.public) })}</>}
            </p>
          </div>
          {/* wide drawing: scrolls sideways on a phone rather than shrinking the names */}
          <div className="overflow-x-auto" dir="ltr" tabIndex={0} role="group" aria-label={t("an.spread")}>
            <div className="min-w-[860px]"><EChart ref={ref} option={tree} height={Math.max(170, 60 + lines(c) * 46)} label={t("an.spread")} /></div>
          </div>
          <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-soft">
            {([["bg-signal-neg", "an.patientZero"], ["bg-signal-info", "an.relay"], ["bg-signal-pos", "an.public"]] as const).map(([dot, k]) => (
              <li key={k} className="flex items-center gap-1.5"><span aria-hidden className={`size-2.5 rounded-full ${dot}`} />{t(k)}</li>
            ))}
            <li>── {t("an.sameText")}</li><li>╌╌ {t("an.closeText")}</li>
          </ul>
          <ol className="divide-y divide-line text-sm">
            {rows.map((r, i) => (
              <li key={`${r.channel}:${r.label}`} className="flex flex-wrap items-baseline gap-x-3 gap-y-0.5 py-2">
                <span className="w-6 shrink-0 tabular-nums text-ink-mute">{i + 1}.</span>
                {r.url
                  ? <a href={r.url} target="_blank" rel="noopener noreferrer nofollow ugc" className={`font-medium hover:underline ${i ? "" : "text-signal-neg"}`}><bdi>{r.label}</bdi></a>
                  : <span className={`font-medium ${i ? "" : "text-signal-neg"}`}><bdi>{r.label}</bdi></span>}
                <span className="text-xs text-ink-mute">{label("channel", r.channel)}{r.published_at ? ` · ${fmtDate(r.published_at)}` : ""}</span>
                <span className="text-xs">{i ? delay(r) : t("an.patientZero")}</span>
                {hasPublic(r) && <span className="text-xs text-ink-soft">{response(r)}</span>}
              </li>
            ))}
          </ol>
        </div>
      )}
    </ChartCard>
  );
}
