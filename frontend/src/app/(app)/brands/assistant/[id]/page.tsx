"use client";

// Brand assistant — review screen. The client ticks, corrects and adds, then submits; an owner or
// administrator approves (the catalog is created) or rejects with a note. Nothing is monitored
// before approval.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { SectorPicker, useSectorCatalog } from "@/components/catalog";
import { useI18n } from "@/components/providers";
import { Badge, Button, Card, ErrorBanner, Spinner, UpgradeLink } from "@/components/ui";
import {
  api, sectorLabel, type BillingOverview, type CatalogDraft, type CatalogSector, type DraftItem,
  type DraftProposal, type DraftSpelling, type DraftWord,
} from "@/lib/api";
import type { MessageKey } from "@/lib/i18n";
import { useCan } from "@/lib/session";
import { STATUS_TONE } from "../status";

const NONE = new Set<string>();

function guessScript(s: string): DraftSpelling["script"] {
  if (/[؀-ۿ]/.test(s)) return "arabic";
  return /[a-z][23579]|[23579][a-z]/i.test(s) ? "arabizi" : "latin";
}

function domain(url: string): string {
  try { return new URL(url).hostname.replace(/^www\./, ""); } catch { return url; }
}

function Spellings({ items, onChange, editable }: {
  items: DraftSpelling[]; onChange: (v: DraftSpelling[]) => void; editable: boolean;
}) {
  const { t } = useI18n();
  const [v, setV] = useState("");
  const add = () => {
    const alias = v.trim();
    if (alias && !items.some((x) => x.alias.toLowerCase() === alias.toLowerCase())) {
      onChange([...items, { alias, script: guessScript(alias), kind: "alias" }]);
    }
    setV("");
  };
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      {items.map((s, i) => (
        <span key={`${s.alias}-${i}`} className="flex items-center gap-1 rounded border border-line px-1.5 py-0.5 text-xs" dir="auto"
              title={`${s.script} · ${s.kind}`}>
          {s.alias}
          {editable && <button aria-label={t("common.delete")} className="opacity-60 hover:opacity-100"
                               onClick={() => onChange(items.filter((_, j) => j !== i))}>×</button>}
        </span>
      ))}
      {editable && (
        <input className="field w-36 py-0.5 text-xs" dir="auto" placeholder={t("ba.addSpelling")} aria-label={t("ba.addSpelling")} value={v}
               onChange={(e) => setV(e.target.value)}
               onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); add(); } }} onBlur={add} />
      )}
    </div>
  );
}

function Items({ title, help, items, onChange, editable, sectors }: {
  title: string; help: string; items: DraftItem[]; onChange: (v: DraftItem[]) => void; editable: boolean;
  sectors: Map<string, CatalogSector & { group: string }>;
}) {
  const { t, locale } = useI18n();
  const groups = useSectorCatalog();
  const set = (i: number, patch: Partial<DraftItem>) => onChange(items.map((x, j) => (j === i ? { ...x, ...patch } : x)));
  const selected = items.filter((x) => x.selected).length;
  // Shown by sector (the list order is kept for editing); items without a sector last.
  const label = (x: DraftItem) => (x.sector_id && sectors.get(x.sector_id) ? sectorLabel(sectors.get(x.sector_id)!, locale) : "");
  const order = items.map((x, i) => i).sort((a, b) => {
    const la = label(items[a]); const lb = label(items[b]);
    return la === lb ? a - b : !la ? 1 : !lb ? -1 : la.localeCompare(lb, locale);
  });
  return (
    <Card title={<span>{title} <span className="text-sm font-normal text-ink-mute">({selected}/{items.length})</span></span>}
          action={editable && (
            <Button variant="ghost" onClick={() => onChange([...items, { name: "", sector_id: null, aliases: [], confidence: "high", sources: [], verify: false, selected: true }])}>
              {t("ba.addItem")}
            </Button>
          )}>
      <p className="mb-3 text-xs text-ink-mute">{help}</p>
      {items.length === 0 && <p className="text-sm text-ink-mute">{t("common.none")}</p>}
      {editable && items.length > 1 && (
        <p className="mb-2 flex gap-4 text-xs">
          <button className="text-brand hover:underline" onClick={() => onChange(items.map((x) => ({ ...x, selected: true })))}>{t("ba.tickAll")}</button>
          <button className="text-brand hover:underline" onClick={() => onChange(items.map((x) => ({ ...x, selected: false })))}>{t("ba.untickAll")}</button>
        </p>
      )}
      <ul className="divide-y divide-line">
        {order.map((i, pos) => {
          const x = items[i];
          const heading = pos === 0 || label(items[order[pos - 1]]) !== label(x);
          return (
          <li key={i} className={`grid gap-2 py-3 md:grid-cols-[auto_1fr_16rem_auto] md:items-start ${x.selected ? "" : "opacity-60"}`}>
            {heading && (
              <p className="text-xs font-medium uppercase tracking-wide text-ink-soft md:col-span-4" dir="auto">
                {label(x) || t("catalog.noSector")}
              </p>
            )}
            <input type="checkbox" className="mt-2.5" aria-label={t("ba.keep")} checked={x.selected} disabled={!editable}
                   onChange={(e) => set(i, { selected: e.target.checked })} />
            <div className="min-w-0 space-y-1.5">
              <div className="flex flex-wrap items-center gap-2">
                {editable
                  ? <input className="field max-w-xs py-1 font-medium" dir="auto" value={x.name} aria-label={t("catalog.name")}
                           onChange={(e) => set(i, { name: e.target.value })} />
                  : <span className="font-medium" dir="auto">{x.name}</span>}
                <Badge tone={x.confidence === "high" ? "brand" : x.confidence === "medium" ? "neutral" : "warn"}>
                  {t(`ba.conf.${x.confidence}` as MessageKey)}
                </Badge>
                {x.verify && <Badge tone="warn">{t("ba.verify")}</Badge>}
              </div>
              <Spellings items={x.aliases} editable={editable} onChange={(aliases) => set(i, { aliases })} />
              {x.sources.length > 0 && (
                <p className="flex flex-wrap gap-2 text-xs">
                  {x.sources.map((u) => (
                    <a key={u} href={u} target="_blank" rel="noopener noreferrer nofollow" className="text-brand hover:underline">{domain(u)}</a>
                  ))}
                </p>
              )}
            </div>
            <div>
              {editable
                ? <SectorPicker groups={groups.data ?? []} hide={NONE} value={x.sector_id ?? ""} onChange={(id) => set(i, { sector_id: id || null })} />
                : <span className="text-sm text-ink-soft" dir="auto">{x.sector_id && sectors.get(x.sector_id) ? sectorLabel(sectors.get(x.sector_id)!, locale) : "—"}</span>}
            </div>
            {editable
              ? <button className="mt-2 text-ink-mute hover:text-signal-neg" aria-label={t("common.delete")}
                        onClick={() => onChange(items.filter((_, j) => j !== i))}>×</button>
              : <span />}
          </li>
          );
        })}
      </ul>
    </Card>
  );
}

function Words({ title, help, items, onChange, editable }: {
  title: string; help: string; items: DraftWord[]; onChange: (v: DraftWord[]) => void; editable: boolean;
}) {
  const { t } = useI18n();
  const [v, setV] = useState("");
  const add = () => {
    const word = v.trim();
    if (word && !items.some((x) => x.word.toLowerCase() === word.toLowerCase())) {
      onChange([...items, { word, reason: "", selected: true }]);
    }
    setV("");
  };
  return (
    <Card title={title}>
      <p className="mb-3 text-xs text-ink-mute">{help}</p>
      <ul className="flex flex-wrap gap-2">
        {items.length === 0 && <li className="text-sm text-ink-mute">—</li>}
        {items.map((w, i) => (
          <li key={`${w.word}-${i}`} title={w.reason || undefined}
              className={`flex items-center gap-1.5 rounded border border-line px-2 py-1 text-sm ${w.selected ? "" : "opacity-50 line-through"}`}>
            <input type="checkbox" checked={w.selected} disabled={!editable} aria-label={t("ba.keep")}
                   onChange={(e) => onChange(items.map((x, j) => (j === i ? { ...x, selected: e.target.checked } : x)))} />
            <span dir="auto">{w.word}</span>
            {w.reason && <span className="text-xs text-ink-mute" dir="auto">· {w.reason}</span>}
          </li>
        ))}
      </ul>
      {editable && (
        <input className="field mt-3 max-w-xs" dir="auto" placeholder={t("ba.addWord")} aria-label={t("ba.addWord")} value={v}
               onChange={(e) => setV(e.target.value)}
               onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); add(); } }} onBlur={add} />
      )}
    </Card>
  );
}

/** What approval will use from the plan: tracked names and competitors per sector. */
function Limits({ d, p }: { d: CatalogDraft; p: DraftProposal }) {
  const { t } = useI18n();
  const canBilling = useCan("billing:read");
  const q = useQuery({ queryKey: ["billing"], enabled: canBilling, queryFn: () => api.get<BillingOverview>("/billing") });
  const adding = (d.brand_id ? 0 : 1) + p.products.filter((x) => x.selected).length;
  const perSector = new Map<string, number>();
  for (const c of p.competitors.filter((x) => x.selected)) perSector.set(c.sector_id ?? "", (perSector.get(c.sector_id ?? "") ?? 0) + 1);
  const maxPer = Math.max(0, ...perSector.values());
  if (!q.data) return <p className="text-sm text-ink-soft">{t("ba.adding", { n: adding })}</p>;
  const used = q.data.usage.max_tracked_names ?? 0;
  const limit = q.data.plan.limits.max_tracked_names ?? null;
  const perLimit = q.data.plan.limits.max_competitors_per_sector ?? null;
  const over = limit !== null && used + adding > limit;
  const overPer = perLimit !== null && maxPer > perLimit;
  return (
    <div className={`rounded border px-3 py-2 text-sm ${over || overPer ? "border-signal-neg/40 text-signal-neg" : "border-line text-ink-soft"}`}>
      {t("ba.limitNames", { used, adding, limit: limit ?? "∞" })}
      {overPer && <> · {t("ba.limitPerSector", { limit: perLimit ?? 0 })}</>}
      {(over || overPer) && <p className="mt-1 flex flex-wrap items-center gap-3 text-xs">{t("ba.limitHelp")} <UpgradeLink /></p>}
    </div>
  );
}

export default function DraftPage() {
  const { id } = useParams<{ id: string }>();
  const { t } = useI18n();
  const qc = useQueryClient();
  const canWrite = useCan("brands:write");
  const canApprove = useCan("catalog:approve");
  const key = ["brand-assistant", id];
  const q = useQuery({
    queryKey: key, queryFn: () => api.get<CatalogDraft>(`/brand-assistant/drafts/${id}`),
    refetchInterval: (query) => (query.state.data?.status === "generating" ? 3000 : false),
  });
  const ref = useSectorCatalog();
  const sectors = useMemo(() => new Map((ref.data ?? []).flatMap((g) => g.sectors.map((s) => [s.id, { ...s, group: g.name }] as const))), [ref.data]);
  const [p, setP] = useState<DraftProposal | null>(null);
  const [dirty, setDirty] = useState(false);
  const [note, setNote] = useState("");
  const d = q.data;
  useEffect(() => { if (d?.proposal && !dirty) setP(d.proposal); }, [d, dirty]);
  const edit = (patch: Partial<DraftProposal>) => { setP((x) => (x ? { ...x, ...patch } : x)); setDirty(true); };

  const after = (x: CatalogDraft) => { qc.setQueryData(key, x); qc.invalidateQueries({ queryKey: ["brand-assistant"] }); setDirty(false); };
  const clean = (x: DraftProposal): DraftProposal => ({
    ...x,
    products: x.products.filter((i) => i.name.trim()).map((i) => ({ ...i, name: i.name.trim() })),
    competitors: x.competitors.filter((i) => i.name.trim()).map((i) => ({ ...i, name: i.name.trim() })),
  });
  const save = useMutation({ mutationFn: () => api.put<CatalogDraft>(`/brand-assistant/drafts/${id}`, clean(p!)), onSuccess: after });
  const submit = useMutation({
    mutationFn: async () => {
      if (dirty) await api.put<CatalogDraft>(`/brand-assistant/drafts/${id}`, clean(p!));
      return api.post<CatalogDraft>(`/brand-assistant/drafts/${id}/submit`, {});
    },
    onSuccess: after,
  });
  const approve = useMutation({
    mutationFn: () => api.post<CatalogDraft>(`/brand-assistant/drafts/${id}/approve`, { note }),
    onSuccess: (x) => { after(x); qc.invalidateQueries({ queryKey: ["brands"] }); qc.invalidateQueries({ queryKey: ["billing"] }); },
  });
  const reject = useMutation({ mutationFn: () => api.post<CatalogDraft>(`/brand-assistant/drafts/${id}/reject`, { note }), onSuccess: after });

  if (q.isLoading) return <Spinner />;
  if (q.error || !d) return <ErrorBanner error={q.error} />;
  const editable = canWrite && (d.status === "ready" || d.status === "rejected");

  return (
    <div className="space-y-6">
      <div>
        <Link href="/brands/assistant" className="text-sm text-brand hover:underline">← {t("ba.title")}</Link>
        <div className="mt-1 flex flex-wrap items-center gap-3">
          <h1 className="text-2xl font-semibold" dir="auto">{d.name}</h1>
          <Badge tone={STATUS_TONE[d.status]}>{t(`ba.status.${d.status}`)}</Badge>
        </div>
        <p className="mt-1 text-sm text-ink-soft">{t(`ba.help.${d.status}`)}</p>
      </div>

      {d.status === "generating" && <Card><div className="flex items-center gap-3 text-sm"><Spinner /> {t("ba.generating")}</div></Card>}
      {d.status === "failed" && (
        <Card>
          <p className="text-sm text-signal-neg">{t(d.error === "ai_not_available" ? "ba.failedAi" : "ba.failed")}</p>
          <Link href="/brands/assistant" className="mt-2 inline-block text-sm text-brand hover:underline">{t("ba.retry")}</Link>
        </Card>
      )}
      {d.status === "rejected" && d.review_note && (
        <Card title={t("ba.rejectedNote")}><p className="whitespace-pre-line text-sm" dir="auto">{d.review_note}</p></Card>
      )}
      {d.status === "approved" && d.brand_id && (
        <Card>
          <p className="text-sm">
            {t(d.monitoring ? "ba.approvedMonitoring" : "ba.approvedNoMonitoring")}{" "}
            <Link className="text-brand hover:underline" href={`/brands/${d.brand_id}`}>{t("ba.openBrand")}</Link>
            {!d.monitoring && <> · <Link className="text-brand hover:underline" href="/monitoring">{t("ba.createMonitoring")}</Link></>}
          </p>
        </Card>
      )}

      {p && (
        <>
          {p.search && (p.search.state === "ok"
            ? <p className="text-sm text-ink-soft">{t("ba.searchOk", { queries: p.search.queries, results: p.search.results })}</p>
            : <Card><p className="text-sm text-signal-warn">{t("ba.searchOff", { reason: p.search.state })}</p></Card>)}
          <Card title={t("ba.parent")}>
            <p className="mb-2 font-medium" dir="auto">{p.parent.name}</p>
            <Spellings items={p.parent.aliases} editable={editable}
                       onChange={(aliases) => edit({ parent: { ...p.parent, aliases } })} />
          </Card>
          <Items title={t("ba.products")} help={t("ba.productsHelp")} items={p.products} editable={editable}
                 sectors={sectors} onChange={(products) => edit({ products })} />
          <Items title={t("ba.competitors")} help={t("ba.competitorsHelp")} items={p.competitors} editable={editable}
                 sectors={sectors} onChange={(competitors) => edit({ competitors })} />
          <div className="grid gap-6 lg:grid-cols-2">
            <Words title={t("catalog.context")} help={t("ba.contextHelp")} items={p.context} editable={editable}
                   onChange={(context) => edit({ context })} />
            <Words title={t("catalog.exclude")} help={t("ba.excludeHelp")} items={p.exclude} editable={editable}
                   onChange={(exclude) => edit({ exclude })} />
          </div>
          {d.evidence.length > 0 && (
            <details className="card p-4">
              <summary className="cursor-pointer text-sm font-medium">{t("ba.evidence", { n: d.evidence.length })}</summary>
              <ol className="mt-3 space-y-2 text-sm">
                {d.evidence.map((e) => (
                  <li key={e.n}>
                    <a href={e.url} target="_blank" rel="noopener noreferrer nofollow" className="text-brand hover:underline" dir="auto">{e.title || domain(e.url)}</a>
                    <span className="ms-2 text-xs text-ink-mute">{domain(e.url)}</span>
                    {e.snippet && <p className="text-xs text-ink-soft" dir="auto">{e.snippet}</p>}
                  </li>
                ))}
              </ol>
            </details>
          )}

          {(editable || (canApprove && d.status === "submitted")) && (
            <Card className="sticky bottom-4 z-10 shadow-lg">
              <div className="space-y-3">
                <Limits d={d} p={p} />
                {editable && (
                  <div className="flex flex-wrap items-center gap-3">
                    <Button variant="ghost" disabled={!dirty || save.isPending} onClick={() => save.mutate()}>{t("common.save")}</Button>
                    <Button disabled={submit.isPending} onClick={() => submit.mutate()}>{t("ba.submit")}</Button>
                    {dirty && <span className="text-xs text-ink-mute">{t("ba.unsaved")}</span>}
                  </div>
                )}
                {canApprove && d.status === "submitted" && (
                  <div className="space-y-2">
                    <textarea className="field min-h-16" dir="auto" placeholder={t("ba.notePlaceholder")} aria-label={t("ba.notePlaceholder")} value={note}
                              onChange={(e) => setNote(e.target.value)} />
                    <div className="flex flex-wrap gap-3">
                      <Button disabled={approve.isPending} onClick={() => approve.mutate()}>{t("ba.approve")}</Button>
                      <Button variant="danger" disabled={reject.isPending} onClick={() => reject.mutate()}>{t("ba.reject")}</Button>
                    </div>
                  </div>
                )}
                <ErrorBanner error={save.error ?? submit.error ?? approve.error ?? reject.error} />
              </div>
            </Card>
          )}
          {d.status === "submitted" && !canApprove && <p className="text-sm text-ink-soft">{t("ba.waiting")}</p>}
        </>
      )}
    </div>
  );
}
