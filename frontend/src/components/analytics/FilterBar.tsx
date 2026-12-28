"use client";

// Sticky filter bar: period (presets or custom days), N-1 comparison, brand, multi-selects,
// active filter chips and reset. The state is the URL (see lib/analytics/filters).
import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { BrandSelect } from "@/components/intel";
import { useI18n } from "@/components/providers";
import { activeCount, LIST_OPTIONS, resetFilters, type ListKey, type PageFilters } from "@/lib/analytics/filters";
import { PERIODS } from "@/lib/analytics/types";
import { api, sectorLabel, type Sector } from "@/lib/api";
import type { MessageKey } from "@/lib/i18n";
import { useTags } from "./DrilldownDrawer";
import { useOptionLabel } from "./labels";

export function FilterBar({ value, onChange }: { value: PageFilters; onChange: (f: PageFilters) => void }) {
  const { t, locale } = useI18n();
  const label = useOptionLabel();
  const set = (patch: Partial<PageFilters>) => onChange({ ...value, ...patch });
  const setList = (k: ListKey, v: string[]) => {
    const next = { ...value };
    next[k] = v;
    onChange(next);
  };
  const today = new Date().toISOString().slice(0, 10);
  const lists: ListKey[] = ["channels", "sentiments", "languages", "contents", "zones"];
  const tags = useTags();
  const sectors = useQuery({ queryKey: ["brand", value.brand, "sectors"], enabled: !!value.brand,
                            queryFn: () => api.get<Sector[]>(`/brands/${value.brand}/sectors`) });
  const tagName = (id: string) => tags.data?.find((x) => x.id === id)?.name ?? "…";

  return (
    <div className="z-20 -mx-1 md:sticky md:top-0 space-y-2 border-b border-line bg-paper/95 px-1 py-3 backdrop-blur">
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex rounded border border-line bg-paper-raised p-0.5" role="group" aria-label={t("an.period")}>
          {[...PERIODS, "custom" as const].map((p) => (
            <button key={p} type="button" aria-pressed={value.period === p}
                    onClick={() => p === "custom"
                      ? set({ period: "custom", start: value.start ?? today, end: value.end ?? today })
                      : set({ period: p, start: null, end: null })}
                    className={`rounded px-2.5 py-1 text-sm ${value.period === p ? "bg-volt font-medium text-volt-ink" : "text-ink-soft hover:bg-paper-sunk"}`}>
              {t(`an.p.${p}` as MessageKey)}
            </button>
          ))}
        </div>
        {value.period === "custom" && (
          <div className="flex items-center gap-1 text-sm">
            <input type="date" className="field w-auto py-1" aria-label={t("an.from")} value={value.start ?? ""} max={value.end ?? today}
                   onChange={(e) => e.target.value && set({ start: e.target.value })} />
            <span aria-hidden>→</span>
            <input type="date" className="field w-auto py-1" aria-label={t("an.to")} value={value.end ?? ""} min={value.start ?? undefined} max={today}
                   onChange={(e) => e.target.value && set({ end: e.target.value })} />
          </div>
        )}
        <label className="flex items-center gap-1.5 text-sm text-ink-soft">
          <input type="checkbox" checked={value.compare} onChange={(e) => set({ compare: e.target.checked })} />
          {t("an.compare")}
        </label>
        <div className="w-44"><BrandSelect value={value.brand ?? ""} onChange={(v) => set({ brand: v || null, sectors: [] })} /></div>
        {value.brand && (sectors.data?.length ?? 0) > 0 && (
          <select className="field w-40" aria-label={t("an.f.sector")} value={value.sectors[0] ?? ""}
                  onChange={(e) => set({ sectors: e.target.value ? [e.target.value] : [] })}>
            <option value="">{t("an.f.allSectors")}</option>
            {sectors.data?.map((s) => <option key={s.id} value={s.id}>{sectorLabel(s, locale)}</option>)}
          </select>
        )}
        {lists.map((k) => (
          <MultiSelect key={k} title={t(`an.f.${k}` as MessageKey)} options={LIST_OPTIONS[k]} selected={value[k]}
                       render={(o) => label(k, o)} onChange={(sel) => setList(k, sel)} />
        ))}
        {(tags.data?.length ?? 0) > 0 && (
          <MultiSelect title={t("an.f.tags")} options={(tags.data ?? []).map((x) => x.id)} selected={value.tags}
                       render={tagName} onChange={(sel) => set({ tags: sel })} />
        )}
        {activeCount(value) > 0 && (
          <button type="button" className="text-sm text-brand hover:underline" onClick={() => onChange(resetFilters(value))}>
            {t("an.reset")}
          </button>
        )}
      </div>
      {activeCount(value) > 0 && (
        <ul className="flex flex-wrap gap-1.5" aria-label={t("an.active")}>
          {lists.flatMap((k) => value[k].map((v) => (
            <li key={`${k}:${v}`}>
              <button type="button" className="flex items-center gap-1 rounded-full border border-line bg-paper-raised px-2 py-0.5 text-xs"
                      aria-label={t("an.removeFilter", { f: label(k, v) })}
                      onClick={() => setList(k, value[k].filter((x) => x !== v))}>
                <span className="text-ink-mute">{t(`an.f.${k}` as MessageKey)}:</span> {label(k, v)} <span aria-hidden>×</span>
              </button>
            </li>
          )))}
          {value.tags.map((v) => (
            <li key={`tag:${v}`}>
              <button type="button" className="flex items-center gap-1 rounded-full border border-line bg-paper-raised px-2 py-0.5 text-xs"
                      aria-label={t("an.removeFilter", { f: tagName(v) })}
                      onClick={() => set({ tags: value.tags.filter((x) => x !== v) })}>
                <span className="text-ink-mute">{t("an.f.tags")}:</span> {tagName(v)} <span aria-hidden>×</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function MultiSelect({ title, options, selected, render, onChange, showCount = true, className = "" }: {
  title: string;
  showCount?: boolean;
  className?: string;
  options: readonly string[];
  selected: string[];
  render: (o: string) => string;
  onChange: (v: string[]) => void;
}) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => { if (box.current && !box.current.contains(e.target as Node)) setOpen(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", close); document.removeEventListener("keydown", esc); };
  }, [open]);
  return (
    <div className="relative" ref={box}>
      <button type="button" aria-haspopup="true" aria-expanded={open} onClick={() => setOpen(!open)}
              className={`rounded border ${className || "px-2.5 py-1 text-sm"} ${selected.length ? "border-brand bg-brand-tint text-brand-strong" : "border-line bg-paper-raised text-ink-soft"}`}>
        {title}{showCount && selected.length ? ` (${selected.length})` : ""} <span aria-hidden>▾</span>
      </button>
      {open && (
        <fieldset className="absolute start-0 z-30 mt-1 w-56 rounded border border-line bg-paper-raised p-2 shadow-lg">
          <legend className="sr-only">{title}</legend>
          {options.map((o) => (
            <label key={o} className="flex items-center gap-2 rounded px-1.5 py-1 text-sm hover:bg-paper-sunk">
              <input type="checkbox" checked={selected.includes(o)}
                     onChange={() => onChange(selected.includes(o) ? selected.filter((x) => x !== o) : [...selected, o])} />
              {render(o)}
            </label>
          ))}
        </fieldset>
      )}
    </div>
  );
}
