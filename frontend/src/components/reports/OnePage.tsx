"use client";

// One-page insight report (Marketing in P1): one component for the screen (responsive, each
// figure opens its mentions) and the print (/print/one-page: exactly one 1080 × 1920 page).
// Everything comes from the report's frozen data (GET /reports/{id}/one-page): the AI's
// checked texts, the figures of the database, the cited mentions' own words (anonymised).
import { useLayoutEffect, useMemo, useRef, useState, type ReactNode } from "react";
import type { EChartsCoreOption } from "echarts/core";
import { EChart } from "@/components/analytics/EChart";
import { useOptionLabel } from "@/components/analytics/labels";
import { useI18n } from "@/components/providers";
import { ReportHeader } from "@/components/reports/ReportHeader";
import type { Drilldown } from "@/lib/analytics/drilldown";
import { fmtChange, fmtNumber, trendOf } from "@/lib/analytics/format";
import { COLORS } from "@/lib/echarts";
import { hasMessage, type MessageKey } from "@/lib/i18n";

type Tone = "risk" | "opportunity" | "watch";
interface Item { title?: string; text?: string; so_what?: string; tone?: Tone; facts: string[]; mentions: string[] }
interface Objection { title: string; text: string; quote: string; facts: string[]; mentions: string[] }
interface PanelRow { key: string; label: string; v: number; w: number; strong?: boolean; note?: number | null; drill: Drilldown | null }
interface Rec { action: string; why: string; area: string; priority: "high" | "medium"; horizon: "now" | "month" | "quarter"; facts: string[]; mentions: string[] }
interface KpiData {
  id: string; label: string; value: number | null; available: boolean; reason: string | null;
  sample: number | null; coverage: number | null; previous: number | null; change: number | null;
  drill: Drilldown | null;
}
export interface OnePageData {
  id: string; status: string; template: "marketing" | "sales"; brand: string; lang: string;
  period: { start: string; end: string; timezone: string }; query: string;
  sectors?: string[]; products_only?: boolean;
  comparison_available: boolean; kpis: KpiData[]; analysed: number; min_sample: number;
  total: number; insufficient: boolean; mode: "ai" | "signals"; generated_at: string;
  visuals: {
    // Marketing
    timeline?: { t: string; v: number }[]; granularity?: "hour" | "day";
    sentiment?: Record<string, number>; channels?: { key: string; v: number }[];
    sov?: { entity: string; is_brand: boolean; v: number; pct: number; drill?: Drilldown }[];
    // Sales
    panels?: { key: "demand" | "products" | "wilayas" | "rivals"; rows: PanelRow[]; label_prefix?: string }[];
  };
  signals: { kind: string; tone: "risk" | "opportunity" | "info"; impact: number; mentions: number;
             params: Record<string, string | number>; drill: Drilldown | null }[];
  themes: { label: string; status: string; count: number; negative: number }[];
  crises: { kind: string; subject: string | null; severity: string; negative: number }[];
  ai: null | {
    verdict: string | null; summary: string[]; insights: Item[]; weak_signals: Item[];
    opportunities: Item[]; risks: Item[]; recommendations: Rec[]; objections?: Objection[];
  };
  verbatims: Record<string, { text: string; platform: string | null }>;
}

const TONE: Record<string, { mark: string; cls: string }> = {
  risk: { mark: "▲", cls: "text-signal-neg" },
  opportunity: { mark: "●", cls: "text-signal-pos" },
  watch: { mark: "■", cls: "text-ink-soft" },
  info: { mark: "■", cls: "text-ink-soft" },
};
const SENTIMENTS = ["positive", "neutral", "negative", "mixed"] as const;
const SENT_COLOR: Record<string, string> = {
  positive: "bg-signal-pos", neutral: "bg-ink-mute", negative: "bg-signal-neg", mixed: "bg-signal-warn",
};
// Arabic script has no italic: slanted by the browser, it reads badly.
const slant = (text: string) => (/[\u0600-\u06FF]/.test(text) ? "" : "italic");
const ruleKey = (kind: string) => `op.rule.${kind.replace(/_level$/, "")}`;
const NOW_KINDS = ["threats", "topic_negative", "channel_negative", "viral", "complaints", "complaints_level"];
// Lists trimmed, one item at a time and in this order, while the printed page overflows.
const TRIM: ("weak_signals" | "opportunities" | "risks" | "insights" | "recommendations" | "summary" | "objections")[] =
  ["weak_signals", "opportunities", "risks", "objections", "insights", "recommendations", "weak_signals", "insights",
   "opportunities", "risks", "objections", "summary", "insights", "recommendations"];
const MIN_LEFT: Record<string, number> = { recommendations: 3, insights: 2, summary: 1, objections: 1 };

export function OnePage({ data, print = false, onDrill, onReady }: {
  data: OnePageData; print?: boolean;
  onDrill?: (d: Drilldown, title: string) => void; onReady?: () => void;
}) {
  const { t, locale } = useI18n();
  const label = useOptionLabel();
  const box = useRef<HTMLDivElement>(null);
  const [trim, setTrim] = useState(0);
  const n = (v: number | null | undefined) => fmtNumber(v ?? 0, locale);
  const tp = (k: string) => `op.${data.template}.${k}` as MessageKey;

  // Print: drop the last items of the lists until the page fits (never a smaller font).
  const ai = useMemo(() => {
    if (!data.ai) return null;
    const copy = { ...data.ai, summary: [...data.ai.summary] } as NonNullable<OnePageData["ai"]>;
    const lists = copy as unknown as Record<string, unknown[]>;
    for (const k of Object.keys(lists)) if (Array.isArray(lists[k])) lists[k] = [...lists[k]];
    for (const k of TRIM.slice(0, trim)) {
      const list = lists[k];
      if (Array.isArray(list) && list.length > (MIN_LEFT[k] ?? 0)) list.pop();
    }
    return copy;
  }, [data.ai, trim]);
  useLayoutEffect(() => {
    if (!print) return;
    const el = box.current;
    if (el && el.scrollHeight > 1920 && trim < TRIM.length) { setTrim(trim + 1); return; }
    const id = setTimeout(() => onReady?.(), 1500);       // the timeline has drawn
    return () => clearTimeout(id);
  }, [print, trim, onReady]);

  const timeline = useMemo<EChartsCoreOption>(() => ({
    grid: { left: 36, right: 8, top: 8, bottom: 22 },
    xAxis: { type: "category", data: (data.visuals.timeline ?? []).map((b) => b.t.slice(5, 10)),
             axisLabel: { fontSize: 12, color: COLORS.soft } },
    yAxis: { type: "value", minInterval: 1, axisLabel: { fontSize: 12, color: COLORS.soft } },
    tooltip: { trigger: "axis" },
    animation: !print,
    series: [{ type: "line", data: (data.visuals.timeline ?? []).map((b) => b.v), smooth: true, symbol: "none",
               lineStyle: { width: 2, color: COLORS.brand }, areaStyle: { color: "rgba(22,163,74,0.12)" } }],
  }), [data.visuals.timeline, print]);

  const drill = (d: Drilldown | null, title: string) =>
    d && onDrill && !print ? () => onDrill(d, title) : undefined;
  const kpiValue = (k: KpiData) => {
    if (!k.available || k.value === null) return "—";
    if (k.label === "nss" || k.label === "products_nss") return `${k.value > 0 ? "+" : ""}${n(k.value)}`;
    if (k.label === "share_of_voice") return `${n(k.value)} %`;
    return fmtNumber(k.value, locale, true);
  };
  const signalParams = (x: OnePageData["signals"][number]) => {
    const p: Record<string, string | number> = { ...x.params };
    if (typeof p.channel === "string") p.channel = label("channel", p.channel);
    if (typeof p.sentiment === "string") p.sentiment = label("sentiment", p.sentiment);
    if (typeof p.topic === "string") p.topic = p.topic.replace(/_/g, " ");
    return p;
  };
  // Without AI: one fixed recommendation per signal, the risks first.
  const rules = data.signals.filter((x) => hasMessage(ruleKey(x.kind)))
    .sort((a, b) => Number(b.tone === "risk") - Number(a.tone === "risk"));
  const quote = (ids: string[]) => ids.map((i) => data.verbatims[i]).find((v) => v && v.text);
  const s = data.visuals.sentiment ?? {};
  const sTotal = SENTIMENTS.reduce((a, k) => a + (s[k] ?? 0), 0);
  const channels = data.visuals.channels ?? [];
  const maxCh = Math.max(1, ...channels.map((c) => c.v));
  const period = `${data.period.start} → ${data.period.end}`;

  return (
    <div ref={box} dir="auto"
         className={print ? "one-page-print flex flex-col gap-5 bg-paper p-12 text-[15px]"
                          : "mx-auto flex max-w-[1080px] flex-col gap-5 text-[15px]"}>
      <ReportHeader kind={t(tp("title"))} title={data.brand}>
        <p className="tabular-nums" dir="ltr">{period}</p>
        {!!data.sectors?.length && <p>{t("op.sector", { names: data.sectors.join(", ") })}{data.products_only ? ` · ${t("op.productsOnly")}` : ""}</p>}
      </ReportHeader>

      {data.insufficient && (
        <p className="rounded border border-signal-warn/50 p-3 text-sm">
          {t("op.insufficient", { n: data.analysed, min: data.min_sample })}
        </p>
      )}

      {ai?.verdict && (
        <section className="space-y-2">
          <p className="text-2xl font-semibold leading-snug">{ai.verdict}</p>
          {ai.summary.length > 0 && (
            <ul className="grid gap-2 md:grid-cols-3">
              {ai.summary.map((x, i) => <li key={i} className="rounded bg-paper-sunk p-3 text-[15px]">{x}</li>)}
            </ul>
          )}
        </section>
      )}

      <section aria-label={t("op.kpis")} className="grid grid-cols-2 gap-3 md:grid-cols-5">
        {data.kpis.map((k) => {
          const trend = trendOf(k.change);
          const onClick = drill(k.drill, t(`op.kpi.${k.label}` as MessageKey));
          const body = (
            <>
              <p className="text-sm text-ink-soft">{t(`op.kpi.${k.label}` as MessageKey)}</p>
              <p className="font-display text-3xl font-bold tabular-nums">{kpiValue(k)}</p>
              <p className="text-sm text-ink-soft">
                {!k.available ? t(`op.reason.${k.reason ?? "na"}` as MessageKey)
                  : !data.comparison_available ? t("op.noHistory")
                  : k.change === null ? "—"
                  : <span className={trend === "up" ? "text-signal-pos" : trend === "down" ? "text-signal-neg" : ""}>
                      {trend === "up" ? "▲" : trend === "down" ? "▼" : "="} {fmtChange(k.change, locale)}
                    </span>}
              </p>
            </>
          );
          return onClick
            ? <button key={k.id} type="button" onClick={onClick} className="card p-3 text-start hover:border-brand">{body}</button>
            : <div key={k.id} className="card p-3 text-start">{body}</div>;
        })}
      </section>

      {data.visuals.panels ? (
        <section className="grid gap-3 md:grid-cols-2">
          {data.visuals.panels.map((pn) => (
            <Panel key={pn.key} title={t(`op.v.${pn.key}` as MessageKey)}>
              <Bars rows={pn.rows.map((r) => {
                const name = pn.label_prefix && hasMessage(`${pn.label_prefix}${r.key}`)
                  ? t(`${pn.label_prefix}${r.key}` as MessageKey) : r.label;
                return { key: r.key, label: name, v: r.v, w: r.w, strong: r.strong,
                         extra: r.note !== undefined && r.note !== null ? `${t("op.nssShort")} ${r.note > 0 ? "+" : ""}${n(r.note)}` : undefined,
                         onClick: drill(r.drill, name) };
              })} fmt={(v) => n(v)} empty={t(pn.key === "rivals" ? "op.noCompetitor" : "op.none")} />
            </Panel>
          ))}
        </section>
      ) : (
      <section className="grid gap-3 md:grid-cols-2">
        <Panel title={t("op.v.timeline")}>
          {(data.visuals.timeline?.length ?? 0) > 1
            ? <EChart option={timeline} height={print ? 150 : 170} label={t("op.v.timeline")} />
            : <p className="text-sm text-ink-mute">{t("op.none")}</p>}
        </Panel>
        <Panel title={t("op.v.sentiment")}>
          {sTotal ? (
            <>
              <div className="flex h-5 overflow-hidden rounded" role="img" aria-label={t("op.v.sentiment")}>
                {SENTIMENTS.map((k) => (s[k] ?? 0) > 0 && (
                  <span key={k} className={SENT_COLOR[k]} style={{ width: `${(100 * (s[k] ?? 0)) / sTotal}%` }} />
                ))}
              </div>
              <ul className="mt-2 grid grid-cols-2 gap-1 text-sm">
                {SENTIMENTS.map((k) => (
                  <li key={k} className="flex items-center gap-2">
                    <span aria-hidden className={`inline-block h-3 w-3 rounded-sm ${SENT_COLOR[k]}`} />
                    {label("sentiment", k)} <span className="tabular-nums text-ink-soft">{n(s[k])} · {Math.round((100 * (s[k] ?? 0)) / sTotal)} %</span>
                  </li>
                ))}
              </ul>
            </>
          ) : <p className="text-sm text-ink-mute">{t("op.none")}</p>}
        </Panel>
        <Panel title={t("op.v.channels")}>
          <Bars rows={channels.map((c) => ({ key: c.key, label: label("channel", c.key), v: c.v, w: c.v / maxCh,
                                                        onClick: drill({ channel: c.key }, label("channel", c.key)) }))}
                fmt={(v) => n(v)} empty={t("op.none")} />
        </Panel>
        <Panel title={t("op.v.sov")}>
          <Bars rows={(data.visuals.sov ?? []).map((e) => ({ key: e.entity, label: e.entity, v: e.pct, w: e.pct / 100, strong: e.is_brand,
                                                   onClick: drill(e.drill ?? { entity: e.entity, entity_types: ["brand", "competitor"] }, e.entity) }))}
                fmt={(v) => `${n(v)} %`} empty={t("op.noCompetitor")} />
        </Panel>
      </section>
      )}

      {ai ? (
        <>
          {ai.insights.length > 0 && (
            <Panel title={t("op.insights")}>
              <ol className="space-y-3">
                {ai.insights.map((i, k) => {
                  const q = quote(i.mentions);
                  return (
                    <li key={k} className="space-y-1">
                      <p className="font-semibold"><span aria-hidden className={TONE[i.tone ?? "watch"].cls}>{TONE[i.tone ?? "watch"].mark} </span>
                        <span className="sr-only">{t(`an.insights.tone.${i.tone === "watch" ? "info" : i.tone ?? "info"}` as MessageKey)} : </span>{i.title}</p>
                      <p>{i.text}</p>
                      {i.so_what && <p className="text-ink-soft"><span className="font-medium">{t("op.soWhat")} </span>{i.so_what}</p>}
                      {q && !print && <p className={`text-sm text-ink-soft ${slant(q.text)}`} dir="auto">« {q.text} »</p>}
                    </li>
                  );
                })}
              </ol>
            </Panel>
          )}
          {(ai.opportunities.length > 0 || ai.risks.length > 0) && (
            <section className="grid gap-3 md:grid-cols-2">
              <Panel title={t(tp("opportunities"))}><Short items={ai.opportunities} tone="opportunity" /></Panel>
              <Panel title={t(tp("risks"))}><Short items={ai.risks} tone="risk" /></Panel>
            </section>
          )}
          {(ai.objections?.length ?? 0) > 0 && (
            <Panel title={t("op.objections")}>
              <ul className="space-y-2">
                {ai.objections!.map((o, k) => {
                  const q = data.verbatims[o.quote];
                  return (
                    <li key={k}>
                      <p className="font-semibold">{o.title}</p>
                      <p className="text-ink-soft">{o.text}</p>
                      {q?.text && <p className={`text-ink-soft ${slant(q.text)}`} dir="auto">« {q.text} »</p>}
                    </li>
                  );
                })}
              </ul>
            </Panel>
          )}
          {ai.weak_signals.length > 0 && (
            <Panel title={t("op.weak")}><Short items={ai.weak_signals} tone="watch" /></Panel>
          )}
          {ai.recommendations.length > 0 && (
            <Panel title={t("op.recommendations")}>
              <ol className="space-y-2">
                {ai.recommendations.map((r, k) => (
                  <li key={k} className="flex gap-3">
                    <span className="font-semibold tabular-nums text-brand">{k + 1}</span>
                    <div className="flex-1">
                      <p className="font-semibold">{r.action}</p>
                      <p className="text-ink-soft">{r.why}</p>
                    </div>
                    <span className="shrink-0 text-sm text-ink-soft">
                      {t(`op.priority.${r.priority}` as MessageKey)} · {t(`op.horizon.${r.horizon}` as MessageKey)}
                    </span>
                  </li>
                ))}
              </ol>
            </Panel>
          )}
        </>
      ) : !data.insufficient && (
        <>
        <Panel title={t("op.insights")}>
          {data.signals.length ? (
            <ol className="space-y-2">
              {data.signals.map((x, k) => {
                const key = `an.insight.${x.kind}`;
                const p = signalParams(x);
                return (
                  <li key={k} className="flex gap-2">
                    <span aria-hidden className={TONE[x.tone].cls}>{TONE[x.tone].mark}</span>
                    <span>{hasMessage(key) ? t(key as MessageKey, p) : x.kind}</span>
                  </li>
                );
              })}
            </ol>
          ) : <p className="text-ink-mute">{t("op.none")}</p>}
        </Panel>
        {rules.length > 0 && (
          <Panel title={t("op.recommendations")}>
            <ol className="space-y-2">
              {rules.map((x, k) => (
                <li key={k} className="flex gap-3">
                  <span className="font-semibold tabular-nums text-brand">{k + 1}</span>
                  <p className="flex-1 font-semibold">{t(ruleKey(x.kind) as MessageKey, signalParams(x))}</p>
                  <span className="shrink-0 text-sm text-ink-soft">
                    {t(x.tone === "risk" ? "op.priority.high" : "op.priority.medium")} · {t(NOW_KINDS.includes(x.kind) ? "op.horizon.now" : "op.horizon.month")}
                  </span>
                </li>
              ))}
            </ol>
          </Panel>
        )}
        </>
      )}

      <footer className="mt-auto border-t border-line pt-3 text-sm text-ink-soft">
        {t("op.footer", { n: data.analysed, total: data.total, end: data.period.end })}
        {" "}{t(tp("limits"))}
      </footer>
    </div>
  );
}

function Panel({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="card space-y-2 p-4">
      <h2 className="flex items-center gap-2 text-base font-bold">
        <span aria-hidden className="h-4 w-1 shrink-0 rounded-full bg-volt [print-color-adjust:exact]" />{title}
      </h2>
      {children}
    </section>
  );
}

function Short({ items, tone }: { items: Item[]; tone: Tone }) {
  const { t } = useI18n();
  if (!items.length) return <p className="text-ink-mute">{t("op.none")}</p>;
  return (
    <ul className="space-y-2">
      {items.map((i, k) => (
        <li key={k}>
          <p className="font-semibold"><span aria-hidden className={TONE[tone].cls}>{TONE[tone].mark} </span>{i.title}</p>
          <p className="text-ink-soft">{i.text}</p>
        </li>
      ))}
    </ul>
  );
}

function Bars({ rows, fmt, empty }: {
  rows: { key: string; label: string; v: number; w: number; strong?: boolean; extra?: string; onClick?: () => void }[];
  fmt: (v: number) => string; empty: string;
}) {
  if (!rows.length) return <p className="text-sm text-ink-mute">{empty}</p>;
  return (
    <ul className="space-y-1.5">
      {rows.map((r) => {
        const inner = (
          <>
            <span className={`w-36 shrink-0 truncate text-start text-sm ${r.strong ? "font-semibold" : ""}`}>{r.label}</span>
            <span className="h-3 flex-1 overflow-hidden rounded bg-paper-sunk">
              <span className={`block h-full ${r.strong ? "bg-brand" : "bg-ink-mute"}`} style={{ width: `${Math.max(2, 100 * r.w)}%` }} />
            </span>
            <span className="w-16 shrink-0 text-end text-sm tabular-nums">{fmt(r.v)}</span>
            {r.extra && <span className="w-20 shrink-0 text-end text-sm tabular-nums text-ink-soft">{r.extra}</span>}
          </>
        );
        return (
          <li key={r.key}>
            {r.onClick
              ? <button type="button" onClick={r.onClick} className="flex w-full items-center gap-2 hover:opacity-80">{inner}</button>
              : <div className="flex items-center gap-2">{inner}</div>}
          </li>
        );
      })}
    </ul>
  );
}
