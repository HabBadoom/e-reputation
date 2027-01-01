"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useI18n } from "@/components/providers";
import { Button, Card, ErrorBanner, Spinner } from "@/components/ui";
import { api, sectorLabel, type CatalogGroup, type CatalogSector } from "@/lib/api";

// Reference list of sectors: the operator keeps one spelling for everyone. Entries are
// retired (not deleted) so brands that use them keep them.
function SectorRow({ s }: { s: CatalogSector }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const [edit, setEdit] = useState(false);
  const [f, setF] = useState({ name_fr: s.name, name_en: s.name_en, name_ar: s.name_ar });
  const save = useMutation({
    mutationFn: (body: Record<string, unknown>) => api.patch(`/admin/sector-catalog/sectors/${s.id}`, body),
    onSuccess: () => { setEdit(false); qc.invalidateQueries({ queryKey: ["admin", "sectors"] }); qc.invalidateQueries({ queryKey: ["sector-catalog"] }); },
  });
  return (
    <li className="py-2">
      {edit ? (
        <form className="grid gap-2 sm:grid-cols-[1fr_1fr_1fr_auto]" onSubmit={(e) => { e.preventDefault(); save.mutate(f); }}>
          <input className="field" required value={f.name_fr} aria-label="FR" onChange={(e) => setF({ ...f, name_fr: e.target.value })} />
          <input className="field" value={f.name_en} aria-label="EN" onChange={(e) => setF({ ...f, name_en: e.target.value })} />
          <input className="field" dir="rtl" value={f.name_ar} aria-label="AR" onChange={(e) => setF({ ...f, name_ar: e.target.value })} />
          <Button type="submit" disabled={save.isPending}>{t("common.save")}</Button>
        </form>
      ) : (
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <span className={s.active ? "font-medium" : "text-ink-mute line-through"}>{s.name}</span>
          <span className="text-ink-mute">{s.name_en}</span>
          <span className="text-ink-mute" dir="rtl">{s.name_ar}</span>
          <span className="ms-auto flex gap-3">
            <button className="text-xs text-brand hover:underline" onClick={() => setEdit(true)}>{t("adm.sec.edit")}</button>
            <button className="text-xs text-brand hover:underline" disabled={save.isPending}
                    onClick={() => save.mutate({ active: !s.active })}>{t(s.active ? "adm.sec.retire" : "adm.sec.restore")}</button>
          </span>
        </div>
      )}
      <ErrorBanner error={save.error} />
    </li>
  );
}

function SectorGroupCard({ g }: { g: CatalogGroup }) {
  const { t, locale } = useI18n();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({ name_fr: "", name_en: "", name_ar: "" });
  const add = useMutation({
    mutationFn: () => api.post("/admin/sector-catalog/sectors", { group_id: g.id, ...f }),
    onSuccess: () => { setF({ name_fr: "", name_en: "", name_ar: "" }); qc.invalidateQueries({ queryKey: ["admin", "sectors"] }); qc.invalidateQueries({ queryKey: ["sector-catalog"] }); },
  });
  return (
    <Card title={<button className="text-start" onClick={() => setOpen(!open)}>
      {open ? "▾" : "▸"} {sectorLabel(g, locale)} <span className="text-xs font-normal text-ink-mute">({g.sectors.filter((x) => x.active).length})</span>
    </button>}>
      {open && (
        <>
          <ul className="divide-y divide-line">{g.sectors.map((s) => <SectorRow key={`${s.id}-${s.active}-${s.name}`} s={s} />)}</ul>
          <form className="mt-3 grid gap-2 sm:grid-cols-[1fr_1fr_1fr_auto]" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
            <input className="field" required placeholder={t("adm.sec.nameFr")} aria-label={t("adm.sec.nameFr")} value={f.name_fr} onChange={(e) => setF({ ...f, name_fr: e.target.value })} />
            <input className="field" placeholder={t("adm.sec.nameEn")} aria-label={t("adm.sec.nameEn")} value={f.name_en} onChange={(e) => setF({ ...f, name_en: e.target.value })} />
            <input className="field" dir="rtl" placeholder={t("adm.sec.nameAr")} aria-label={t("adm.sec.nameAr")} value={f.name_ar} onChange={(e) => setF({ ...f, name_ar: e.target.value })} />
            <Button type="submit" disabled={add.isPending}>{t("common.add")}</Button>
          </form>
          <ErrorBanner error={add.error} />
        </>
      )}
    </Card>
  );
}

export function SectorCatalogEditor() {
  const { t } = useI18n();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["admin", "sectors"], queryFn: () => api.get<CatalogGroup[]>("/admin/sector-catalog") });
  const [f, setF] = useState({ name_fr: "", name_en: "", name_ar: "" });
  const add = useMutation({
    mutationFn: () => api.post("/admin/sector-catalog/groups", f),
    onSuccess: () => { setF({ name_fr: "", name_en: "", name_ar: "" }); qc.invalidateQueries({ queryKey: ["admin", "sectors"] }); qc.invalidateQueries({ queryKey: ["sector-catalog"] }); },
  });
  if (q.error) return <ErrorBanner error={q.error} />;
  if (!q.data) return <Spinner />;
  return (
    <div className="space-y-4">
      <p className="text-sm text-ink-soft">{t("adm.sec.help")}</p>
      {q.data.map((g) => <SectorGroupCard key={g.id} g={g} />)}
      <Card title={t("adm.sec.newGroup")}>
        <form className="grid gap-2 sm:grid-cols-[1fr_1fr_1fr_auto]" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
          <input className="field" required placeholder={t("adm.sec.nameFr")} aria-label={t("adm.sec.nameFr")} value={f.name_fr} onChange={(e) => setF({ ...f, name_fr: e.target.value })} />
          <input className="field" placeholder={t("adm.sec.nameEn")} aria-label={t("adm.sec.nameEn")} value={f.name_en} onChange={(e) => setF({ ...f, name_en: e.target.value })} />
          <input className="field" dir="rtl" placeholder={t("adm.sec.nameAr")} aria-label={t("adm.sec.nameAr")} value={f.name_ar} onChange={(e) => setF({ ...f, name_ar: e.target.value })} />
          <Button type="submit" disabled={add.isPending}>{t("common.add")}</Button>
        </form>
        <ErrorBanner error={add.error} />
      </Card>
    </div>
  );
}
