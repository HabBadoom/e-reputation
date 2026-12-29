"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type KeyboardEvent, useId, useMemo, useState } from "react";
import { api, sectorLabel, type BillingOverview, type CatalogGroup, type Competitor, type Keyword, type Product, type Sector } from "@/lib/api";
import { filterSectors } from "@/lib/sectors";
import { useCan } from "@/lib/session";
import { splitList } from "@/lib/format";
import { useI18n } from "./providers";
import { Badge, Button, Card, ErrorBanner, Field } from "./ui";

type Named = Product | Competitor;

const sectorsKey = (brandId: string) => ["brand", brandId, "sectors"];

function useSectors(brandId: string) {
  return useQuery({ queryKey: sectorsKey(brandId), queryFn: () => api.get<Sector[]>(`/brands/${brandId}/sectors`) });
}

/** "Noms suivis : 4 / 10" — shown to those who can see the plan. */
export function TrackedNames() {
  const { t } = useI18n();
  const canBilling = useCan("billing:read");
  const q = useQuery({ queryKey: ["billing"], enabled: canBilling,
                       queryFn: () => api.get<BillingOverview>("/billing") });
  if (!q.data) return null;
  const used = q.data.usage.max_tracked_names ?? 0;
  const limit = q.data.plan.limits.max_tracked_names ?? null;
  return (
    <p className={`text-sm ${limit !== null && used >= limit ? "text-signal-neg" : "text-ink-soft"}`}>
      {t("catalog.trackedNames")} : <span className="tabular-nums">{used}{limit !== null ? ` / ${limit}` : ""}</span>
      {limit !== null && used >= limit && <> · {t("catalog.limitReached")}</>}
    </p>
  );
}

export function useSectorCatalog() {
  return useQuery({ queryKey: ["sector-catalog"], staleTime: 10 * 60_000,
                    queryFn: () => api.get<CatalogGroup[]>("/sector-catalog") });
}

/** Type the first letters of a sector (in French, English or Arabic) or browse the whole list,
 * grouped. Keyboard: ↑ ↓ to move, Enter to choose, Escape to close. */
export function SectorPicker({ groups, hide, value, onChange, labelledBy }: {
  groups: CatalogGroup[]; hide: Set<string>; value: string; onChange: (id: string) => void;
  labelledBy?: string;
}) {
  const { t, locale } = useI18n();
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const listId = useId();
  const results = useMemo(() => filterSectors(groups, query, hide), [groups, query, hide]);
  const flat = results.flatMap((r) => r.sectors);
  const chosen = groups.flatMap((g) => g.sectors).find((x) => x.id === value);
  const choose = (id: string) => {
    onChange(id);
    setQuery("");
    setOpen(false);
  };
  const onKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown") { e.preventDefault(); setOpen(true); setActive((a) => Math.min(a + 1, flat.length - 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setActive((a) => Math.max(a - 1, 0)); }
    else if (e.key === "Enter" && open && flat[active]) { e.preventDefault(); choose(flat[active].id); }
    else if (e.key === "Escape") setOpen(false);
  };
  let i = -1;
  return (
    <div className="relative">
      <input className="field" role="combobox" aria-expanded={open} aria-controls={listId}
             aria-labelledby={labelledBy} aria-label={labelledBy ? undefined : t("catalog.sectorSearch")} aria-autocomplete="list" dir="auto" autoComplete="off"
             placeholder={t("catalog.sectorSearch")}
             value={open || !chosen ? query : sectorLabel(chosen, locale)}
             onFocus={() => { setOpen(true); setActive(0); }}
             onBlur={() => setTimeout(() => setOpen(false), 150)}
             onChange={(e) => { setQuery(e.target.value); setOpen(true); setActive(0); if (value) onChange(""); }}
             onKeyDown={onKey} />
      {open && (
        <ul id={listId} role="listbox"
            className="absolute z-20 mt-1 max-h-80 w-full overflow-auto rounded border border-line bg-paper-raised py-1 shadow-lg">
          {flat.length === 0 && <li className="px-3 py-2 text-sm text-ink-mute">{t("catalog.sectorNoMatch")}</li>}
          {results.map(({ group, sectors }) => (
            <li key={group.id} role="presentation">
              <p className="px-3 pt-2 text-xs font-medium uppercase tracking-wide text-ink-soft" dir="auto">{sectorLabel(group, locale)}</p>
              <ul role="group">
                {sectors.map((x) => {
                  i += 1;
                  const idx = i;
                  return (
                    <li key={x.id} role="option" aria-selected={idx === active} dir="auto"
                        className={`cursor-pointer px-3 py-1.5 text-sm ${idx === active ? "bg-brand-tint text-brand-strong" : "hover:bg-paper"}`}
                        onMouseEnter={() => setActive(idx)}
                        onMouseDown={(e) => { e.preventDefault(); choose(x.id); }}>
                      {sectorLabel(x, locale)}
                    </li>
                  );
                })}
              </ul>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** Lines of business of the brand, picked from the operator's reference list so names are the
 * same for everyone (no "Huile" / "huiles" duplicates). */
export function SectorsCard({ brandId, canWrite }: { brandId: string; canWrite: boolean }) {
  const { t, locale } = useI18n();
  const qc = useQueryClient();
  const list = useSectors(brandId);
  const ref = useSectorCatalog();
  const [pick, setPick] = useState("");
  const refresh = () => qc.invalidateQueries({ queryKey: ["brand", brandId] });
  const add = useMutation({
    mutationFn: () => api.post(`/brands/${brandId}/sectors`, { catalog_id: pick }),
    onSuccess: () => { setPick(""); refresh(); },
  });
  const del = useMutation({
    mutationFn: (id: string) => api.del(`/brands/${brandId}/sectors/${id}`),
    onSuccess: refresh,
  });
  const taken = new Set((list.data ?? []).flatMap((s) => (s.catalog_id ? [s.catalog_id] : [])));
  return (
    <Card title={t("catalog.sectors")}>
      <p className="mb-3 text-xs text-ink-mute">{t("catalog.sectorsHelp")}</p>
      <ul className="mb-4 flex flex-wrap gap-2">
        {list.data?.length === 0 && <li className="text-sm text-ink-mute">{t("common.none")}</li>}
        {list.data?.map((s) => (
          <li key={s.id} className="flex items-center gap-2 rounded border border-line px-2 py-1 text-sm">
            <span dir="auto" className="font-medium">{sectorLabel(s, locale)}</span>
            {!s.catalog_id && <Badge tone="warn">{t("catalog.sectorLegacy")}</Badge>}
            <span className="text-xs text-ink-mute tabular-nums">
              {s.products} {t("catalog.productsShort")} · {s.competitors} {t("catalog.competitorsShort")}
            </span>
            {canWrite && <button aria-label={t("common.delete")} className="opacity-60 hover:opacity-100"
                                 title={t("catalog.sectorDeleteHelp")} onClick={() => del.mutate(s.id)}>×</button>}
          </li>
        ))}
      </ul>
      {canWrite && (
        <form className="flex flex-wrap items-end gap-2" onSubmit={(e) => { e.preventDefault(); if (pick) add.mutate(); }}>
          <div className="min-w-64 flex-1">
            <span className="label" id={`sector-pick-${brandId}`}>{t("catalog.sectorPick")}</span>
            <SectorPicker groups={ref.data ?? []} hide={taken} value={pick} onChange={setPick}
                          labelledBy={`sector-pick-${brandId}`} />
          </div>
          <Button type="submit" disabled={add.isPending || !pick}>{t("common.add")}</Button>
        </form>
      )}
      {canWrite && <p className="mt-2 text-xs text-ink-mute">{t("catalog.sectorMissing")}</p>}
      <div className="mt-2"><ErrorBanner error={add.error ?? del.error} /></div>
    </Card>
  );
}

/** Products and competitors share the same shape in the UI: a name plus other spellings,
 * grouped by sector. A competitor without a sector competes in all of them. */
export function NamedListCard({ brandId, kind, canWrite }: {
  brandId: string; kind: "products" | "competitors"; canWrite: boolean;
}) {
  const { t, locale } = useI18n();
  const qc = useQueryClient();
  const key = ["brand", brandId, kind];
  const list = useQuery({ queryKey: key, queryFn: () => api.get<Named[]>(`/brands/${brandId}/${kind}`) });
  const sectors = useSectors(brandId);
  const [name, setName] = useState("");
  const [aliases, setAliases] = useState("");
  const [sector, setSector] = useState("");
  const refresh = () => {
    qc.invalidateQueries({ queryKey: key });
    qc.invalidateQueries({ queryKey: sectorsKey(brandId) });
    qc.invalidateQueries({ queryKey: ["billing"] });
  };
  const add = useMutation({
    mutationFn: () => api.post(`/brands/${brandId}/${kind}`, { name, aliases: splitList(aliases), sector_id: sector || null }),
    onSuccess: () => { setName(""); setAliases(""); refresh(); },
  });
  const move = useMutation({
    mutationFn: ({ id, sectorId }: { id: string; sectorId: string }) =>
      api.patch(`/brands/${brandId}/${kind}/${id}`, { sector_id: sectorId || null }),
    onSuccess: refresh,
  });
  const del = useMutation({
    mutationFn: (id: string) => api.del(`/brands/${brandId}/${kind}/${id}`),
    onSuccess: refresh,
  });
  const none = t(kind === "products" ? "catalog.noSector" : "catalog.allSectors");
  const groups = [...(sectors.data ?? []).map((s) => ({ id: s.id, name: sectorLabel(s, locale) })), { id: "", name: none }]
    .map((g) => ({ ...g, items: (list.data ?? []).filter((x) => (x.sector_id ?? "") === g.id) }))
    .filter((g) => g.items.length > 0);
  const hasSectors = (sectors.data?.length ?? 0) > 0;

  return (
    <Card title={t(kind === "products" ? "catalog.products" : "catalog.competitors")}>
      {kind === "products" && <div className="mb-3"><TrackedNames /></div>}
      {list.data?.length === 0 && <p className="mb-4 text-sm text-ink-mute">{t("common.none")}</p>}
      {groups.map((g) => (
        <div key={g.id || "none"} className="mb-4">
          {hasSectors && <p className="mb-1 text-xs font-medium uppercase tracking-wide text-ink-soft" dir="auto">{g.name}</p>}
          <ul className="divide-y divide-line">
            {g.items.map((item) => (
              <li key={item.id} className="flex items-start justify-between gap-3 py-2">
                <div className="min-w-0">
                  <p className="text-sm font-medium">{item.name}</p>
                  {item.aliases.length > 0 && (
                    <p className="mt-0.5 flex flex-wrap gap-1" dir="auto">
                      {item.aliases.map((a) => <Badge key={a}>{a}</Badge>)}
                    </p>
                  )}
                </div>
                {canWrite && (
                  <div className="flex shrink-0 items-center gap-2">
                    {hasSectors && (
                      <select className="field w-auto py-1 text-xs" aria-label={t("catalog.sector")}
                              value={item.sector_id ?? ""} disabled={move.isPending}
                              onChange={(e) => move.mutate({ id: item.id, sectorId: e.target.value })}>
                        <option value="">{none}</option>
                        {sectors.data?.map((s) => <option key={s.id} value={s.id}>{sectorLabel(s, locale)}</option>)}
                      </select>
                    )}
                    <button aria-label={t("common.delete")} className="text-ink-mute hover:text-signal-neg"
                            onClick={() => del.mutate(item.id)}>×</button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </div>
      ))}
      {canWrite && (
        <form className={`grid gap-2 sm:items-end ${hasSectors ? "sm:grid-cols-[1fr_1.2fr_auto_auto]" : "sm:grid-cols-[1fr_1.4fr_auto]"}`}
              onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
          <Field label={t("catalog.name")} required dir="auto" value={name} onChange={(e) => setName(e.target.value)} />
          <Field label={t("catalog.aliasesInline")} dir="auto" value={aliases} onChange={(e) => setAliases(e.target.value)} />
          {hasSectors && (
            <label><span className="label">{t("catalog.sector")}</span>
              <select className="field" value={sector} onChange={(e) => setSector(e.target.value)}>
                <option value="">{none}</option>
                {sectors.data?.map((s) => <option key={s.id} value={s.id}>{sectorLabel(s, locale)}</option>)}
              </select>
            </label>
          )}
          <Button type="submit" disabled={add.isPending}>{t("common.add")}</Button>
        </form>
      )}
      <div className="mt-2"><ErrorBanner error={add.error ?? move.error ?? del.error} /></div>
    </Card>
  );
}

export function KeywordsCard({ brandId, canWrite }: { brandId: string; canWrite: boolean }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const key = ["brand", brandId, "keywords"];
  const list = useQuery({ queryKey: key, queryFn: () => api.get<Keyword[]>(`/brands/${brandId}/keywords`) });
  const [expression, setExpression] = useState("");
  const [kind, setKind] = useState<Keyword["kind"]>("include");
  const add = useMutation({
    mutationFn: () => api.post(`/brands/${brandId}/keywords`, { expression, kind }),
    onSuccess: () => { setExpression(""); qc.invalidateQueries({ queryKey: key }); },
  });
  const del = useMutation({
    mutationFn: (id: string) => api.del(`/brands/${brandId}/keywords/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: key }),
  });
  const group = (k: Keyword["kind"]) => list.data?.filter((x) => x.kind === k) ?? [];

  return (
    <Card title={t("catalog.keywords")}>
      <p className="mb-4 text-xs text-ink-mute">{t("catalog.keywordsHelp")}</p>
      {(["include", "context", "exclude"] as const).map((k) => (
        <div key={k} className="mb-3">
          <p className="mb-1 text-xs font-medium uppercase tracking-wide text-ink-soft">
            {t(`catalog.${k}` as const)}
          </p>
          {k === "context" && <p className="mb-1 text-xs text-ink-mute">{t("catalog.contextHelp")}</p>}
          <ul className="flex flex-wrap gap-2">
            {group(k).length === 0 && <li className="text-sm text-ink-mute">—</li>}
            {group(k).map((kw) => (
              <li key={kw.id} className={`flex items-center gap-2 rounded border px-2 py-1 text-sm ${
                k === "exclude" ? "border-signal-neg/30 text-signal-neg" : "border-line"}`}>
                <span dir="auto">{kw.expression}</span>
                {canWrite && <button aria-label={t("common.delete")} className="opacity-60 hover:opacity-100"
                                     onClick={() => del.mutate(kw.id)}>×</button>}
              </li>
            ))}
          </ul>
        </div>
      ))}
      {canWrite && (
        <form className="mt-4 flex flex-wrap items-end gap-2" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
          <div className="min-w-48 flex-1">
            <Field label={t("catalog.keywords")} required dir="auto" value={expression}
                   onChange={(e) => setExpression(e.target.value)} />
          </div>
          <select className="field w-auto" value={kind} aria-label={t("brands.kind")}
                  onChange={(e) => setKind(e.target.value as Keyword["kind"])}>
            <option value="include">{t("catalog.include")}</option>
            <option value="context">{t("catalog.context")}</option>
            <option value="exclude">{t("catalog.exclude")}</option>
          </select>
          <Button type="submit" disabled={add.isPending}>{t("common.add")}</Button>
        </form>
      )}
      <div className="mt-2"><ErrorBanner error={add.error ?? del.error} /></div>
    </Card>
  );
}
