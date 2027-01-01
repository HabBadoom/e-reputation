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
import { hasPublic, lines, media, mediumOf, steps, type Cascade } from "@/lib/analytics/spread";
import type { Geography, MediaFlow, Propagation, Spread } from "@/lib/analytics/types";
import { api } from "@/lib/api";
import { CATEGORICAL, COLORS } from "@/lib/echarts";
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
      <FlowCard flows={x?.flows ?? []} loading={q.isLoading} error={!!q.error} />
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

const MEDIA_COLOR: Record<string, string> = { web: CATEGORICAL[1], facebook: CATEGORICAL[3], instagram: CATEGORICAL[4],
  tiktok: CATEGORICAL[5], youtube: CATEGORICAL[7], x: COLORS.mute };
const mediaColor = (m: string) => MEDIA_COLOR[m] ?? COLORS.brand;

function useDelay() {
  const { t, locale } = useI18n();
  const n = (v: number) => fmtNumber(v, locale, true);
  return (hours: number) => (hours < 1 ? t("an.within1h") : hours < 48 ? t("an.plusHours", { n: n(Math.round(hours)) }) : t("an.plusDays", { n: n(Math.round(hours / 24)) }));
}

/** From one medium to the others, all stories together: where they start, where they go. */
function FlowCard({ flows, loading, error }: { flows: MediaFlow[]; loading: boolean; error: boolean }) {
  const { t, locale } = useI18n();
  const label = useOptionLabel();
  const delay = useDelay();
  const ref = useRef<EChartHandle>(null);
  const option = useMemo<EChartsCoreOption | null>(() => {
    if (!flows.length) return null;
    const name = (id: string) => label("channel", id.slice(2));
    const from = [...new Set(flows.map((f) => `a:${f.source}`))], to = [...new Set(flows.map((f) => `b:${f.target}`))];
    return {
      animation: false, tooltip: { trigger: "item" },
      series: [{
        type: "sankey", left: 130, right: 130, top: 12, bottom: 12, nodeGap: 22, nodeWidth: 16, draggable: false,
        emphasis: { focus: "adjacency" }, lineStyle: { color: "gradient", opacity: 0.35, curveness: 0.5 },
        label: { color: COLORS.ink, fontSize: 12, formatter: (p: { name: string }) => name(p.name) },
        data: [...from, ...to].map((id) => ({ name: id, itemStyle: { color: mediaColor(id.slice(2)) }, label: { position: id.startsWith("a:") ? "left" : "right" } })),
        links: flows.map((f) => ({ source: `a:${f.source}`, target: `b:${f.target}`, value: f.relays })),
        tooltip: { formatter: (p: { dataType: string; name: string; data: { source?: string; target?: string; value?: number } }) =>
          p.dataType === "edge" && p.data.source && p.data.target
            ? `${name(p.data.source)} → ${name(p.data.target)} : ${t("an.relaysN", { n: p.data.value ?? 0 })}` : name(p.name) },
      }],
    };
  }, [flows, label, t]);
  const ends = new Set(flows.map((f) => f.source)).size, targets = new Set(flows.map((f) => f.target)).size;
  return (
    <ChartCard title={t("an.flows")} info={t("an.i.flows")} chart={ref} file="medias"
               data={{ columns: [t("an.startedOn"), t("an.relayedOn"), t("an.col.relays"), t("an.col.stories"), t("an.col.hours")],
                       rows: flows.map((f) => [label("channel", f.source), label("channel", f.target), f.relays, f.stories, f.hours]) }}>
      {!option ? <ChartState kind={loading ? "loading" : error ? "error" : "empty"} height={200} message={error ? undefined : t("an.noFlow")} /> : (
        <div className="space-y-4">
          <div className="overflow-x-auto" dir="ltr" tabIndex={0} role="group" aria-label={t("an.flows")}>
            <div className="min-w-[520px]">
              <div className="flex justify-between text-xs text-ink-mute"><span>{t("an.startedOn")}</span><span>{t("an.relayedOn")}</span></div>
              <EChart ref={ref} option={option} height={Math.max(150, 70 * Math.max(ends, targets))} label={t("an.flows")} />
            </div>
          </div>
          <ul className="divide-y divide-line text-sm">
            {flows.map((f) => (
              <li key={`${f.source}:${f.target}`} className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-0.5 py-2">
                <span className="font-medium"><bdi>{label("channel", f.source)}</bdi> <span aria-hidden className="inline-block rtl:rotate-180">→</span> <bdi>{label("channel", f.target)}</bdi></span>
                <span className="text-xs text-ink-soft">{t("an.relaysN", { n: fmtNumber(f.relays, locale) })} · {t("an.storiesN", { n: fmtNumber(f.stories, locale) })} · {t("an.usualDelay", { d: delay(f.hours) })}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </ChartCard>
  );
}

/** The whole chain of one story, chosen in a list: who published first, who relayed it and
 *  when, and what the public did with each publication. */
function StoryCard({ stories, loading, error }: { stories: Cascade[]; loading: boolean; error: boolean }) {
  const { t, locale, fmtDate } = useI18n();
  const label = useOptionLabel();
  const ref = useRef<EChartHandle>(null);
  const [picked, setPicked] = useState<string | null>(null);
  const [by, setBy] = useState<"media" | "date">("media");
  const c = stories.find((s) => s.id === picked) ?? stories[0];
  const wait = useDelay();
  const named = (s: Spread) => s.label || t("an.postOn", { m: label("channel", s.channel) });
  const n = (v: number) => fmtNumber(v, locale, true);

  const response = (s: Spread) => [
    s.comments && t("an.commentsN", { n: n(s.comments) }),
    s.reactions && t("an.reactionsN", { n: n(s.reactions) }),
    s.shares && t("an.sharesN", { n: n(s.shares) }),
  ].filter(Boolean).join(" · ");
  const delay = (s: Spread) => wait(s.hours);
  const how = (s: Spread) => (s.via ? t("an.viaLink", { who: s.via }) : t(s.same_text ? "an.sameText" : "an.closeText"));

  const tree = useMemo<EChartsCoreOption | null>(() => {
    if (!c) return null;
    const short = (s: string) => (s.length > 26 ? `${s.slice(0, 25)}…` : s);
    const publicOf = (s: Spread) => (hasPublic(s)
      ? [{ name: response(s), tip: response(s), symbolSize: 8, itemStyle: { color: COLORS.positive } }] : []);
    const root = {
      name: `${short(named(c.origin))}\n${label("channel", mediumOf(c.origin.channel))}`, tip: `${t("an.patientZero")} : ${named(c.origin)} (${label("channel", c.origin.channel)})`,
      symbolSize: 20, itemStyle: { color: COLORS.negative }, label: { position: "top", distance: 8, align: "center", fontWeight: "bold" },
      children: [
        ...publicOf(c.origin),
        ...(by === "media"
          ? media(c).map((m) => ({ title: `${label("channel", m.key)}  ${delay(m.relays[0])}`, color: mediaColor(m.key), relays: m.relays }))
          : steps(c).map((s) => ({ title: t(`an.step.${s.key}`), color: COLORS.mute, relays: s.relays }))
        ).map((s) => ({
          name: s.title, tip: `${s.title} : ${t("an.relaysN", { n: s.relays.length })}`, symbol: "roundRect", symbolSize: by === "media" ? 16 : 12,
          itemStyle: { color: s.color }, label: { position: "top", distance: 6, align: "center" },
          children: s.relays.map((r) => ({
            name: `${short(named(r))}  ${delay(r)}`, tip: `${named(r)} (${label("channel", r.channel)})<br/>${delay(r)} · ${how(r)}`,
            symbolSize: 12, itemStyle: { color: COLORS.info }, lineStyle: { type: r.same_text || r.via ? "solid" : "dashed" },
            children: publicOf(r),
            // A name with an answer after it sits above its dot; the others, all at the end of
            // their line, have the room on the right.
            ...(hasPublic(r) ? { label: { position: "top", distance: 5, align: "center" } } : {}),
          })),
        })),
      ],
    };
    return {
      animation: false, tooltip: { formatter: (p: { data: { tip?: string; name: string } }) => p.data.tip ?? p.data.name },
      series: [{
        type: "tree", data: [root], orient: "LR", left: 100, right: [c.origin, ...c.reposts].some(hasPublic) ? 300 : 200, top: 28, bottom: 16, initialTreeDepth: -1,
        expandAndCollapse: false, symbol: "circle", lineStyle: { color: "#9aa6a2", width: 1.5, curveness: 0.5 },
        label: { color: COLORS.ink, fontSize: 11 }, leaves: { label: { position: "right", align: "left" } },
      }],
    };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [c, by, locale, t, label]);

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
                {stories.map((s) => <option key={s.id} value={s.id}>{`${(s.title || named(s.origin)).slice(0, 90)} (${t("an.relaysN", { n: s.reposts.length })})`}</option>)}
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
          {c.reposts.length > 0 && (
            <div className="no-print flex flex-wrap gap-2" role="group" aria-label={t("an.spread")}>
              {(["media", "date"] as const).map((k) => (
                <button key={k} type="button" aria-pressed={by === k} onClick={() => setBy(k)}
                        className={`rounded-full px-3 py-1 ${by === k ? "bg-volt font-medium text-volt-ink" : "text-ink-soft hover:bg-paper-sunk"}`}>{t(`an.by.${k}`)}</button>
              ))}
            </div>
          )}
          {/* wide drawing: scrolls sideways on a phone rather than shrinking the names */}
          <div className="overflow-x-auto" dir="ltr" tabIndex={0} role="group" aria-label={t("an.spread")}>
            <div className="min-w-[860px]">
              {/* A new drawing for each tree: ECharts leaves the lines of the previous one behind. */}
              <EChart key={`${by}:${c.id}:${rows.map((r) => `${r.channel}/${r.label}/${r.hours}`).join("|")}`} ref={ref} option={tree} height={Math.max(170, 60 + lines(c, (by === "media" ? media(c) : steps(c)).length) * 46)} label={t("an.spread")} /></div>
          </div>
          <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-soft">
            {([["bg-signal-neg", "an.patientZero"], ["bg-signal-info", "an.relay"], ["bg-signal-pos", "an.public"]] as const).map(([dot, k]) => (
              <li key={k} className="flex items-center gap-1.5"><span aria-hidden className={`size-2.5 rounded-full ${dot}`} />{t(k)}</li>
            ))}
            <li>── {t("an.sameOrLink")}</li><li>╌╌ {t("an.closeText")}</li>
          </ul>
          <ol className="divide-y divide-line text-sm">
            {rows.map((r, i) => (
              <li key={`${r.channel}:${r.label}:${i}`} className="flex flex-wrap items-baseline gap-x-3 gap-y-0.5 py-2">
                <span className="w-6 shrink-0 tabular-nums text-ink-mute">{i + 1}.</span>
                {r.url
                  ? <a href={r.url} target="_blank" rel="noopener noreferrer nofollow ugc" className={`font-medium hover:underline ${i ? "" : "text-signal-neg"}`}><bdi>{named(r)}</bdi></a>
                  : <span className={`font-medium ${i ? "" : "text-signal-neg"}`}><bdi>{named(r)}</bdi></span>}
                <span className="text-xs text-ink-mute">{label("channel", r.channel)}{r.published_at ? ` · ${fmtDate(r.published_at)}` : ""}</span>
                <span className="text-xs">{i ? `${delay(r)}${r.via ? ` · ${how(r)}` : ""}` : t("an.patientZero")}</span>
                {hasPublic(r) && <span className="text-xs text-ink-soft">{response(r)}</span>}
              </li>
            ))}
          </ol>
        </div>
      )}
    </ChartCard>
  );
}
