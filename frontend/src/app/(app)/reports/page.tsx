"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { MultiSelect } from "@/components/analytics/FilterBar";
import { BrandSelect, useBrands } from "@/components/intel";
import { useI18n } from "@/components/providers";
import { Badge, Button, Card, ErrorBanner, Spinner } from "@/components/ui";
import { api, type Page, type Report, type ReportFormat, type ReportKind } from "@/lib/api";
import { DEFAULTS, toSearch } from "@/lib/analytics/filters";
import { PERIODS, TABS, type PeriodKey, type TabKey } from "@/lib/analytics/types";
import { LOCALES, type Locale, type MessageKey } from "@/lib/i18n";
import { useCan } from "@/lib/session";

const KINDS: ReportKind[] = ["daily", "weekly", "monthly", "crisis", "competitor", "custom"];
const FORMATS: ReportFormat[] = ["pdf", "xlsx", "csv", "html"];

function size(n: number | null) {
  if (!n) return "";
  return n > 1_000_000 ? `${(n / 1_000_000).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1000))} kB`;
}

/** Analytics as a PDF: every tab, or the tabs the client ticks, with the Analytics filters. */
function AnalyticsReport() {
  const { t, locale } = useI18n();
  const qc = useQueryClient();
  const [all, setAll] = useState(true);
  const [sections, setSections] = useState<string[]>([...TABS]);
  const [period, setPeriod] = useState<PeriodKey | "custom">("30d");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [brand, setBrand] = useState("");
  const [zones, setZones] = useState<string[]>(["dz"]);
  const [lang, setLang] = useState<Locale>(locale);
  const custom = period === "custom";
  const query = toSearch({
    ...DEFAULTS, period: custom && from && to ? "custom" : custom ? "30d" : period,
    start: custom && from && to ? from : null, end: custom && from && to ? to : null,
    brand: brand || null, zones,
  });
  const chosen = all ? [...TABS] : TABS.filter((k) => sections.includes(k));
  const preview = `/print/analytics?${query}${query ? "&" : ""}sections=${chosen.join(",")}`;
  const create = useMutation({
    mutationFn: () => api.post<Report>("/reports", {
      kind: "analytics", format: "pdf", locale: lang, query, sections: all ? null : chosen,
    }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["reports"] }),
  });
  const tab = (k: string) => t(`an.tab.${k}` as MessageKey);
  return (
    <Card title={t("rep.analytics.title")}>
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); create.mutate(); }}>
        <p className="text-sm text-ink-soft">{t("rep.analytics.hint")}</p>
        <fieldset className="space-y-2">
          <legend className="label">{t("rep.analytics.content")}</legend>
          <div className="flex flex-wrap items-center gap-4 text-sm">
            <label className="flex items-center gap-2">
              <input type="radio" name="content" checked={all} onChange={() => setAll(true)} />
              {t("rep.analytics.all")}
            </label>
            <label className="flex items-center gap-2">
              <input type="radio" name="content" checked={!all} onChange={() => setAll(false)} />
              {t("rep.analytics.custom")}
            </label>
            {!all && (
              <MultiSelect title={chosen.length ? chosen.map(tab).join(", ") : t("rep.analytics.pick")} showCount={false}
                           className="field max-w-xl truncate text-start" options={[...TABS]} selected={sections}
                           render={tab} onChange={setSections} />
            )}
          </div>
        </fieldset>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <label className="block"><span className="label">{t("an.period")}</span>
            <select className="field" value={period} onChange={(e) => setPeriod(e.target.value as PeriodKey | "custom")}>
              {PERIODS.map((p) => <option key={p} value={p}>{t(`an.p.${p}` as MessageKey)}</option>)}
              <option value="custom">{t("rep.kind.custom")}</option>
            </select>
          </label>
          <label className="block"><span className="label">{t("intel.brand")}</span>
            <BrandSelect value={brand} onChange={setBrand} />
          </label>
          <div className="block"><span className="label">{t("zone.label")}</span>
            <MultiSelect title={zones.length ? zones.map((z) => t(`zone.${z}` as MessageKey)).join(", ") : t("zone.all")}
                         showCount={false} className="field w-full text-start" options={["dz", "unknown", "foreign"]}
                         selected={zones} render={(z) => t(`zone.${z}` as MessageKey)} onChange={setZones} />
          </div>
          <label className="block"><span className="label">{t("rep.language")}</span>
            <select className="field" value={lang} onChange={(e) => setLang(e.target.value as Locale)}>
              {LOCALES.map((l) => <option key={l} value={l}>{t(`lang.${l}`)}</option>)}
            </select>
          </label>
        </div>
        {custom && (
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="block"><span className="label">{t("rep.from")}</span>
              <input type="date" className="field" value={from} onChange={(e) => setFrom(e.target.value)} required /></label>
            <label className="block"><span className="label">{t("rep.to")}</span>
              <input type="date" className="field" value={to} onChange={(e) => setTo(e.target.value)} required /></label>
          </div>
        )}
        <ErrorBanner error={create.error} />
        <div className="flex flex-wrap items-center gap-3">
          <Button type="submit" disabled={create.isPending || chosen.length === 0}>{t("rep.analytics.generate")}</Button>
          <a href={preview} target="_blank" rel="noopener" className="text-sm text-brand hover:underline">{t("rep.analytics.preview")}</a>
          {create.isSuccess && <span className="text-sm text-signal-pos">{t("rep.analytics.queued")}</span>}
        </div>
      </form>
    </Card>
  );
}

function NewReport() {
  const { t, locale } = useI18n();
  const qc = useQueryClient();
  const [kind, setKind] = useState<ReportKind>("weekly");
  const [format, setFormat] = useState<ReportFormat>("pdf");
  const [lang, setLang] = useState<Locale>(locale);
  const [brand, setBrand] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const create = useMutation({
    mutationFn: () => api.post<Report>("/reports", {
      kind, format, locale: lang, brand_id: brand || null,
      ...(kind === "custom" && from && to
        ? { period_start: new Date(`${from}T00:00:00`).toISOString(), period_end: new Date(`${to}T23:59:59`).toISOString() }
        : {}),
    }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["reports"] }),
  });
  return (
    <Card title={t("rep.classic")}>
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); create.mutate(); }}>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <label className="block"><span className="label">{t("rep.kind")}</span>
            <select className="field" value={kind} onChange={(e) => setKind(e.target.value as ReportKind)}>
              {KINDS.map((k) => <option key={k} value={k}>{t(`rep.kind.${k}`)}</option>)}
            </select>
          </label>
          <label className="block"><span className="label">{t("intel.brand")}</span>
            <BrandSelect value={brand} onChange={setBrand} />
          </label>
          <label className="block"><span className="label">{t("rep.format")}</span>
            <select className="field" value={format} onChange={(e) => setFormat(e.target.value as ReportFormat)}>
              {FORMATS.map((f) => <option key={f} value={f}>{t(`rep.fmt.${f}`)}</option>)}
            </select>
          </label>
          <label className="block"><span className="label">{t("rep.language")}</span>
            <select className="field" value={lang} onChange={(e) => setLang(e.target.value as Locale)}>
              {LOCALES.map((l) => <option key={l} value={l}>{t(`lang.${l}`)}</option>)}
            </select>
          </label>
        </div>
        {kind === "custom" && (
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="block"><span className="label">{t("rep.from")}</span>
              <input type="date" className="field" value={from} onChange={(e) => setFrom(e.target.value)} required /></label>
            <label className="block"><span className="label">{t("rep.to")}</span>
              <input type="date" className="field" value={to} onChange={(e) => setTo(e.target.value)} required /></label>
          </div>
        )}
        <p className="text-xs text-ink-mute">{t(`rep.help.${kind}`)}</p>
        <ErrorBanner error={create.error} />
        <Button type="submit" disabled={create.isPending}>{t("rep.generate")}</Button>
      </form>
    </Card>
  );
}

export default function ReportsPage() {
  const { t, fmtDate } = useI18n();
  const qc = useQueryClient();
  const canCreate = useCan("reports:create");
  const brands = useBrands().data?.items ?? [];
  const q = useQuery({
    queryKey: ["reports"],
    queryFn: () => api.get<Page<Report>>("/reports?limit=100"),
    // Poll only while something is being generated.
    refetchInterval: (query) =>
      query.state.data?.items.some((r) => r.status === "queued" || r.status === "running") ? 3000 : false,
  });
  const del = useMutation({ mutationFn: (id: string) => api.del(`/reports/${id}`), onSuccess: () => qc.invalidateQueries({ queryKey: ["reports"] }) });
  const brandName = (id: string | null) => (id ? brands.find((b) => b.id === id)?.name ?? "—" : t("intel.allBrands"));

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">{t("rep.title")}</h1>
        <p className="mt-1 text-sm text-ink-soft">{t("rep.subtitle")}</p>
      </div>
      {canCreate && <AnalyticsReport />}
      {canCreate && <NewReport />}
      <ErrorBanner error={q.error ?? del.error} />
      {q.isLoading ? <Spinner /> : q.data?.items.length === 0 ? (
        <p className="rounded border border-dashed border-line p-6 text-center text-sm text-ink-mute">{t("rep.none")}</p>
      ) : (
        <ul className="space-y-2">
          {q.data?.items.map((r) => (
            <li key={r.id} className="card flex flex-wrap items-center justify-between gap-3 p-4 text-sm">
              <div>
                <p className="font-semibold">{t(`rep.kind.${r.kind}`)} · {brandName(r.brand_id)}
                  {r.kind === "analytics" && r.sections && r.sections.length < TABS.length && (
                    <span className="ms-2 text-xs font-normal text-ink-soft">
                      ({r.sections.map((k) => t(`an.tab.${k as TabKey}` as MessageKey)).join(", ")})
                    </span>
                  )}
                  <span className="ms-2 font-mono text-xs uppercase text-ink-mute">{r.format} · {r.locale}</span></p>
                <p className="mt-1 text-xs text-ink-soft">
                  {fmtDate(r.period_start)} → {fmtDate(r.period_end)} · {t("rep.requested", { d: fmtDate(r.created_at) })}
                </p>
                {r.error && <p className="mt-1 text-xs text-signal-neg">{t("rep.failed")}</p>}
              </div>
              <div className="flex items-center gap-2">
                {r.status === "ready" ? (
                  <a className="inline-flex items-center rounded bg-brand px-3.5 py-2 text-sm font-medium text-white hover:bg-brand-strong"
                     href={`/api/v1/reports/${r.id}/download`} download>
                    {t("rep.download")} <span className="ms-1 text-xs opacity-80">{size(r.size_bytes)}</span>
                  </a>
                ) : (
                  <Badge tone={r.status === "failed" ? "neg" : "warn"}>{t(`rep.st.${r.status}`)}</Badge>
                )}
                {canCreate && <Button variant="danger" onClick={() => del.mutate(r.id)}>{t("common.delete")}</Button>}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
