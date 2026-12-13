"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { useI18n } from "@/components/providers";
import { Badge, Button, Card, ErrorBanner, Spinner } from "@/components/ui";
import { api, sectorLabel, type CatalogGroup, type CatalogSector, type SourceSuggestion, type AdminPlan, type AdminScannerAccount, type AdminTenantRow, type ConnectorReview, type PlatformStats, type ScannerBrandChoice, type ScannerReviewItem, type ScannerReviewQueue } from "@/lib/api";
import { fmtDay, fmtMoney, parseMoney } from "@/lib/billing";
import type { MessageKey } from "@/lib/i18n";

const ENTITLEMENTS = [
  "max_brands", "max_monitoring_projects", "max_members", "min_frequency_minutes",
  "max_competitors_per_brand", "max_keywords_per_brand", "max_browser_missions_per_day",
  "max_ai_tasks_per_day", "max_mentions_per_month", "max_ai_calls_per_month",
  "max_reports_per_month", "max_webhooks", "max_concurrent_browser_missions", "max_retention_days",
  "max_facebook_posts_per_month", "max_facebook_comments_per_month", "max_tiktok_results_per_month",
  "max_reddit_results_per_month", "max_linkedin_results_per_month", "max_youtube_results_per_month",
  "max_instagram_posts_per_month", "max_instagram_comments_per_month",
  "max_tracked_names", "max_competitors_per_sector", "max_brand_assistant_runs_per_day",
] as const;
type Tab = "orgs" | "social" | "plans" | "sectors" | "connectors" | "scanner";

function money(m: Record<string, number> | null, locale: "fr" | "ar" | "en") {
  const e = Object.entries(m ?? {});
  return e.length ? e.map(([c, v]) => fmtMoney(v, c, locale)).join(" · ") : "—";
}

function Overview() {
  const { t, locale } = useI18n();
  const s = useQuery({ queryKey: ["admin", "stats"], queryFn: () => api.get<PlatformStats>("/admin/stats") });
  const rows = useQuery({ queryKey: ["admin", "tenants"], queryFn: () => api.get<AdminTenantRow[]>("/admin/tenants") });
  const [q, setQ] = useState("");
  if (s.error || rows.error) return <ErrorBanner error={s.error ?? rows.error} />;
  if (!s.data || !rows.data) return <Spinner />;
  const st = s.data;
  const tiles: [string, string][] = [
    [t("adm.tenants"), String(st.tenants)],
    [t("adm.users"), String(st.users)],
    [t("adm.active"), String((st.subscriptions?.active ?? 0) + (st.subscriptions?.past_due ?? 0))],
    [t("adm.trialing"), String(st.subscriptions?.trialing ?? 0)],
    [t("adm.requests"), String(st.pending_requests)],
    [t("adm.outstanding"), money(st.outstanding, locale)],
    [t("adm.paid30"), money(st.paid_last_30d, locale)],
    [t("adm.mentionsMonth"), (st.usage_month?.mentions_collected ?? 0).toLocaleString()],
  ];
  const list = rows.data.filter((r) => !q || `${r.name} ${r.slug}`.toLowerCase().includes(q.toLowerCase()));
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {tiles.map(([k, v]) => (
          <div key={k} className="card p-4">
            <p className="text-xs text-ink-mute">{k}</p>
            <p className="mt-1 text-lg font-semibold tabular-nums">{v}</p>
          </div>
        ))}
      </div>
      <Card title={t("adm.orgs")} action={
        <input className="field !w-48" placeholder={t("common.search")} value={q} onChange={(e) => setQ(e.target.value)} />}>
        <div className="-mx-5 -my-5 overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-xs text-ink-mute">
              <tr className="border-b border-line">
                {["org", "plan", "status", "members", "brands", "mentions", "ai", "invoices"].map((h) =>
                  <th key={h} className="px-4 py-2 text-start font-medium">{t(`adm.col.${h}` as MessageKey)}</th>)}
              </tr>
            </thead>
            <tbody>
              {list.map((r) => (
                <tr key={r.tenant_id} className="border-b border-line last:border-0 hover:bg-paper-sunk/50">
                  <td className="px-4 py-2">
                    <Link className="font-medium text-brand hover:underline" href={`/admin/tenants/${r.tenant_id}`}>{r.name}</Link>
                    {r.pending_request && <span className="ms-2"><Badge tone="warn">{t("adm.request")}</Badge></span>}
                    <p className="text-xs text-ink-mute">{fmtDay(r.created_at, locale)}</p>
                  </td>
                  <td className="px-4 py-2">{r.plan_name}</td>
                  <td className="px-4 py-2">
                    <Badge tone={r.status === "active" ? "brand" : r.status === "trialing" ? "neutral" : "neg"}>{t(`bill.st.${r.status}` as MessageKey)}</Badge>
                    {r.status === "trialing" && r.trial_ends_at && <p className="text-xs text-ink-mute">{fmtDay(r.trial_ends_at, locale)}</p>}
                  </td>
                  <td className="px-4 py-2 tabular-nums">{r.members}</td>
                  <td className="px-4 py-2 tabular-nums">{r.brands}</td>
                  <td className="px-4 py-2 tabular-nums">{r.mentions_month.toLocaleString()}</td>
                  <td className="px-4 py-2 tabular-nums">{r.ai_calls_month.toLocaleString()}</td>
                  <td className="px-4 py-2 tabular-nums">{r.open_invoices}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}

function PlanEditor({ p }: { p: AdminPlan }) {
  const { t, locale } = useI18n();
  const qc = useQueryClient();
  const refresh = () => qc.invalidateQueries({ queryKey: ["admin", "plans"] });
  const [meta, setMeta] = useState({ name: p.name, description: p.description, is_active: p.is_active, is_public: p.is_public, sort_order: p.sort_order });
  const [ents, setEnts] = useState<Record<string, string>>(
    Object.fromEntries(ENTITLEMENTS.map((k) => [k, p.entitlements[k] === null || p.entitlements[k] === undefined ? "" : String(p.entitlements[k])])));
  const [price, setPrice] = useState({ currency: "DZD", billing_interval: "month", amount: "" });
  const saveMeta = useMutation({ mutationFn: () => api.patch(`/admin/plans/${p.key}`, meta), onSuccess: refresh });
  const saveEnts = useMutation({
    mutationFn: () => api.put(`/admin/plans/${p.key}/entitlements`,
      Object.fromEntries(Object.entries(ents).map(([k, v]) => [k, v.trim() === "" ? null : Number(v)]))),
    onSuccess: refresh,
  });
  const addPrice = useMutation({
    mutationFn: () => api.post(`/admin/plans/${p.key}/prices`, {
      currency: price.currency, billing_interval: price.billing_interval, amount_minor: parseMoney(price.amount) }),
    onSuccess: () => { setPrice({ ...price, amount: "" }); refresh(); },
  });
  const delPrice = useMutation({ mutationFn: (id: string) => api.del(`/admin/plans/${p.key}/prices/${id}`), onSuccess: refresh });
  return (
    <Card title={<span className="flex items-center gap-2">{p.name} <code className="text-xs text-ink-mute">{p.key}</code>
      {p.is_default && <Badge>{t("adm.default")}</Badge>}
      {!p.is_active && <Badge tone="neg">{t("adm.inactive")}</Badge>}
      {p.is_public && <Badge tone="brand">{t("adm.public")}</Badge>}</span>}>
      <div className="grid gap-6 lg:grid-cols-3">
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); saveMeta.mutate(); }}>
          <label className="block"><span className="label">{t("adm.planName")}</span>
            <input className="field" value={meta.name} onChange={(e) => setMeta({ ...meta, name: e.target.value })} /></label>
          <label className="block"><span className="label">{t("adm.description")}</span>
            <textarea className="field" rows={3} value={meta.description} onChange={(e) => setMeta({ ...meta, description: e.target.value })} /></label>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={meta.is_active}
            onChange={(e) => setMeta({ ...meta, is_active: e.target.checked })} />{t("adm.isActive")}</label>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={meta.is_public}
            onChange={(e) => setMeta({ ...meta, is_public: e.target.checked })} />{t("adm.isPublic")}</label>
          <label className="block"><span className="label">{t("adm.order")}</span>
            <input className="field" type="number" min={0} value={meta.sort_order} onChange={(e) => setMeta({ ...meta, sort_order: Number(e.target.value) })} /></label>
          <ErrorBanner error={saveMeta.error} />
          <Button type="submit" variant="ghost" disabled={saveMeta.isPending}>{t("common.save")}</Button>
        </form>
        <form className="space-y-2" onSubmit={(e) => { e.preventDefault(); saveEnts.mutate(); }}>
          <p className="label">{t("adm.limits")}</p>
          <p className="text-xs text-ink-mute">{t("adm.limitsHelp")}</p>
          {ENTITLEMENTS.map((k) => (
            <label key={k} className="flex items-center justify-between gap-2 text-sm">
              <span className="text-ink-soft">{t(`plan.${k}` as MessageKey)}</span>
              <input className="field !w-24 text-end" inputMode="numeric" placeholder="∞" value={ents[k]}
                     onChange={(e) => setEnts({ ...ents, [k]: e.target.value.replace(/[^0-9]/g, "") })} />
            </label>
          ))}
          <ErrorBanner error={saveEnts.error} />
          <Button type="submit" variant="ghost" disabled={saveEnts.isPending}>{t("common.save")}</Button>
        </form>
        <div className="space-y-3">
          <p className="label">{t("adm.prices")}</p>
          {p.prices.length === 0 && <p className="text-sm text-ink-mute">{t("adm.noPrice")}</p>}
          <ul className="space-y-1 text-sm">
            {p.prices.map((x) => (
              <li key={x.id} className="flex items-center justify-between gap-2">
                <span className="tabular-nums">{fmtMoney(x.amount_minor, x.currency, locale)} {t(`bill.per.${x.billing_interval}`)}</span>
                <button className="text-xs text-signal-neg hover:underline" onClick={() => x.id && delPrice.mutate(x.id)}>{t("common.delete")}</button>
              </li>
            ))}
          </ul>
          <form className="flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); addPrice.mutate(); }}>
            <select className="field !w-auto" value={price.currency} onChange={(e) => setPrice({ ...price, currency: e.target.value })}>
              {["DZD", "EUR", "USD"].map((c) => <option key={c}>{c}</option>)}
            </select>
            <select className="field !w-auto" value={price.billing_interval} onChange={(e) => setPrice({ ...price, billing_interval: e.target.value })}>
              <option value="month">{t("bill.monthly")}</option><option value="year">{t("bill.yearly")}</option>
            </select>
            <input className="field !w-32" inputMode="decimal" placeholder={t("adm.amountHt")} value={price.amount}
                   onChange={(e) => setPrice({ ...price, amount: e.target.value })} />
            <Button type="submit" variant="ghost" disabled={parseMoney(price.amount) === null || !price.amount || addPrice.isPending}>{t("common.add")}</Button>
          </form>
          <p className="text-xs text-ink-mute">{t("adm.priceHelp")}</p>
          <ErrorBanner error={addPrice.error ?? delPrice.error} />
        </div>
      </div>
    </Card>
  );
}

function Plans() {
  const { t } = useI18n();
  const q = useQuery({ queryKey: ["admin", "plans"], queryFn: () => api.get<AdminPlan[]>("/admin/plans") });
  if (q.error) return <ErrorBanner error={q.error} />;
  if (!q.data) return <Spinner />;
  return (
    <div className="space-y-4">
      <p className="text-sm text-ink-soft">{t("adm.plansHelp")}</p>
      {q.data.map((p) => <PlanEditor key={`${p.key}-${JSON.stringify(p.prices)}`} p={p} />)}
    </div>
  );
}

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
            <input className="field" required placeholder={t("adm.sec.nameFr")} value={f.name_fr} onChange={(e) => setF({ ...f, name_fr: e.target.value })} />
            <input className="field" placeholder={t("adm.sec.nameEn")} value={f.name_en} onChange={(e) => setF({ ...f, name_en: e.target.value })} />
            <input className="field" dir="rtl" placeholder={t("adm.sec.nameAr")} value={f.name_ar} onChange={(e) => setF({ ...f, name_ar: e.target.value })} />
            <Button type="submit" disabled={add.isPending}>{t("common.add")}</Button>
          </form>
          <ErrorBanner error={add.error} />
        </>
      )}
    </Card>
  );
}

function SectorCatalogEditor() {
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
          <input className="field" required placeholder={t("adm.sec.nameFr")} value={f.name_fr} onChange={(e) => setF({ ...f, name_fr: e.target.value })} />
          <input className="field" placeholder={t("adm.sec.nameEn")} value={f.name_en} onChange={(e) => setF({ ...f, name_en: e.target.value })} />
          <input className="field" dir="rtl" placeholder={t("adm.sec.nameAr")} value={f.name_ar} onChange={(e) => setF({ ...f, name_ar: e.target.value })} />
          <Button type="submit" disabled={add.isPending}>{t("common.add")}</Button>
        </form>
        <ErrorBanner error={add.error} />
      </Card>
    </div>
  );
}

function ConnectorRow({ c }: { c: ConnectorReview }) {
  const { t, fmtDate } = useI18n();
  const qc = useQueryClient();
  const [status, setStatus] = useState(c.review_status);
  const [notes, setNotes] = useState(c.review_notes);
  const save = useMutation({
    mutationFn: () => api.patch(`/admin/connectors/${c.key}`, { review_status: status, review_notes: notes }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin", "connectors"] }),
  });
  const cats = Array.isArray(c.data_categories) ? c.data_categories.join(", ") : c.data_categories;
  return (
    <Card title={<span className="flex items-center gap-2">{c.name} <code className="text-xs text-ink-mute">{c.key}</code>
      <Badge tone={c.review_status === "approved" ? "brand" : c.review_status === "rejected" ? "neg" : "warn"}>{t(`adm.rev.${c.review_status}` as MessageKey)}</Badge></span>}>
      <dl className="grid gap-x-6 gap-y-2 text-sm md:grid-cols-2">
        <div><dt className="text-xs text-ink-mute">{t("adm.access")}</dt><dd>{c.access_method}</dd></div>
        <div><dt className="text-xs text-ink-mute">{t("adm.basis")}</dt><dd>{c.legal_basis}</dd></div>
        <div><dt className="text-xs text-ink-mute">{t("adm.data")}</dt><dd>{cats || "—"}</dd></div>
        <div><dt className="text-xs text-ink-mute">{t("adm.restrictions")}</dt><dd>{c.restrictions || "—"}</dd></div>
      </dl>
      {c.reviewed_at && <p className="mt-3 text-xs text-ink-mute">{t("adm.reviewedBy", { who: c.reviewed_by ?? "", date: fmtDate(c.reviewed_at) })}</p>}
      <form className="mt-4 grid gap-3 md:grid-cols-[200px_1fr_auto] md:items-end" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <label className="block"><span className="label">{t("adm.decision")}</span>
          <select className="field" value={status} onChange={(e) => setStatus(e.target.value as ConnectorReview["review_status"])}>
            {(["pending_legal_review", "approved", "rejected"] as const).map((s) => <option key={s} value={s}>{t(`adm.rev.${s}`)}</option>)}
          </select>
        </label>
        <label className="block"><span className="label">{t("adm.notes")}</span>
          <input className="field" value={notes} placeholder={t("adm.notesPlaceholder")} onChange={(e) => setNotes(e.target.value)} />
        </label>
        <Button type="submit" variant="ghost" disabled={save.isPending}>{t("common.save")}</Button>
      </form>
      <ErrorBanner error={save.error} />
    </Card>
  );
}

function Connectors() {
  const { t } = useI18n();
  const q = useQuery({ queryKey: ["admin", "connectors"], queryFn: () => api.get<ConnectorReview[]>("/admin/connectors") });
  if (q.error) return <ErrorBanner error={q.error} />;
  if (!q.data) return <Spinner />;
  return (
    <div className="space-y-4">
      <p className="rounded border border-signal-warn/30 bg-signal-warn/10 px-3 py-2 text-sm text-signal-warn">{t("adm.legalFlag")}</p>
      {q.data.map((c) => <ConnectorRow key={c.key} c={c} />)}
    </div>
  );
}

// AynPulse Scanner accounts: each has its own organization, linked automatically. Only
// platform administrators revoke or restore that access.
function ScannerAccounts() {
  const { t, fmtDate } = useI18n();
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: ["admin", "scanner"],
    queryFn: () => api.get<AdminScannerAccount[]>("/admin/scanner/accounts"),
  });
  const change = useMutation({
    mutationFn: ({ id, action, reason }: { id: string; action: "revoke" | "restore"; reason?: string }) =>
      api.post<AdminScannerAccount>(`/admin/scanner/accounts/${id}/${action}`, action === "revoke" ? { reason } : {}),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin", "scanner"] }),
  });
  return (
    <div className="space-y-4">
      <p className="text-sm text-ink-soft">{t("adm.scanner.intro")}</p>
      <ErrorBanner error={q.error ?? change.error} />
      {q.isLoading && <Spinner />}
      {q.data && q.data.length === 0 && <p className="text-sm text-ink-mute">{t("adm.scanner.none")}</p>}
      {q.data && q.data.length > 0 && (
        <Card>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-xs text-ink-mute">
                <tr>
                  <th className="pb-2 text-start font-medium">{t("adm.scanner.account")}</th>
                  <th className="pb-2 text-start font-medium">{t("adm.scanner.collections")}</th>
                  <th className="pb-2 text-start font-medium">{t("adm.scanner.lastLogin")}</th>
                  <th className="pb-2 text-start font-medium">{t("adm.scanner.access")}</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {q.data.map((r) => (
                  <tr key={r.account_id} className="border-t border-line align-top">
                    <td className="py-2">
                      <div>{r.full_name}</div>
                      <div className="text-xs text-ink-mute" dir="ltr">{r.email}</div>
                    </td>
                    <td className="py-2 tabular-nums">{r.collections}</td>
                    <td className="py-2">{r.last_login_at ? fmtDate(r.last_login_at) : "—"}</td>
                    <td className="py-2">
                      <Badge tone={r.anypulse_access === "active" ? "brand" : "neg"}>
                        {t(r.anypulse_access === "active" ? "adm.scanner.active" : "adm.scanner.revoked")}
                      </Badge>
                      {r.access_revoke_reason && <div className="mt-1 text-xs text-ink-mute">{r.access_revoke_reason}</div>}
                    </td>
                    <td className="py-2 text-end">
                      {r.anypulse_access === "active" && (
                        <Button variant="danger" disabled={change.isPending} onClick={() => {
                          const reason = window.prompt(t("adm.scanner.reasonPrompt"));
                          if (reason !== null) change.mutate({ id: r.account_id, action: "revoke", reason });
                        }}>{t("adm.scanner.revoke")}</Button>
                      )}
                      {r.anypulse_access === "revoked" && (
                        <Button variant="ghost" disabled={change.isPending}
                                onClick={() => change.mutate({ id: r.account_id, action: "restore" })}>
                          {t("adm.scanner.restore")}
                        </Button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  );
}

export default function AdminPage() {
  const { t } = useI18n();
  const [tab, setTab] = useState<Tab>("orgs");
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold">{t("adm.title")}</h1>
        <p className="mt-1 text-sm text-ink-soft">{t("adm.subtitle")}</p>
      </div>
      <div role="tablist" className="flex gap-1 border-b border-line">
        {(["orgs", "social", "plans", "sectors", "connectors", "scanner"] as const).map((k) => (
          <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
                  className={`-mb-px border-b-2 px-3 py-2 text-sm ${tab === k ? "border-brand font-medium text-brand-strong" : "border-transparent text-ink-soft hover:text-ink"}`}>
            {t(`adm.tab.${k}`)}
          </button>
        ))}
      </div>
      {tab === "orgs" ? <Overview /> : tab === "social" ? <SocialQueue /> : tab === "plans" ? <Plans /> : tab === "sectors" ? <SectorCatalogEditor /> : tab === "connectors" ? <Connectors /> : <div className="space-y-8"><ScannerReview /><ScannerAccounts /></div>}
    </div>
  );
}

// Phase 7: sent screenshots AynPulse could not attribute with confidence. The administrator
// picks the followed brands (every organisation following them receives the content) or
// discards it.
function ScannerReview() {
  const { t } = useI18n();
  const q = useQuery({ queryKey: ["admin", "scanner-review"], queryFn: () => api.get<ScannerReviewQueue>("/admin/scanner/review") });
  const brands = useQuery({ queryKey: ["admin", "scanner-brands"], queryFn: () => api.get<ScannerBrandChoice[]>("/admin/scanner/brands") });
  return (
    <section className="space-y-3">
      <h2 className="text-lg font-semibold">{t("adm.scannerReview.title")}{q.data ? ` (${q.data.total})` : ""}</h2>
      <p className="text-sm text-ink-soft">{t("adm.scannerReview.intro")}</p>
      <ErrorBanner error={q.error ?? brands.error} />
      {q.isLoading && <Spinner />}
      {q.data && q.data.total === 0 && <p className="text-sm text-ink-mute">{t("adm.scannerReview.none")}</p>}
      {q.data?.items.map((it) => <ScannerReviewCard key={it.item_id} item={it} brands={brands.data ?? []} />)}
    </section>
  );
}

function ScannerReviewCard({ item, brands }: { item: ScannerReviewItem; brands: ScannerBrandChoice[] }) {
  const { t, fmtDate } = useI18n();
  const qc = useQueryClient();
  const [chosen, setChosen] = useState<string[]>(item.suggested);
  const [filter, setFilter] = useState("");
  const decide = useMutation({
    mutationFn: (discard: boolean) => api.post(`/admin/scanner/review/${item.item_id}`, discard ? { discard: true } : { brands: chosen }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin", "scanner-review"] }),
  });
  const shown = brands.filter((b) => b.name.toLowerCase().includes(filter.toLowerCase())).slice(0, 40);
  const toggle = (n: string) => setChosen((c) => (c.includes(n) ? c.filter((x) => x !== n) : [...c, n]));
  return (
    <Card>
      <div className="grid gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <div>
          {item.has_image ? (
            <a href={`/api/v1/admin/scanner/items/${item.item_id}/image`} target="_blank" rel="noreferrer">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={`/api/v1/admin/scanner/items/${item.item_id}/image`} alt="" loading="lazy"
                   className="max-h-96 w-full rounded border border-line bg-paper-sunk object-contain" />
            </a>
          ) : <p className="text-xs text-ink-mute">{t("adm.scannerReview.noImage")}</p>}
          <p className="mt-2 text-xs text-ink-mute">
            {[item.platform, item.page_or_group, item.dialog_title].filter(Boolean).join(" · ")} · {fmtDate(item.sent_at)}
          </p>
          {!item.validated && <Badge tone="warn">{t("adm.scannerReview.unvalidated")}</Badge>}
        </div>
        <div className="space-y-3">
          <ol className="max-h-64 space-y-1 overflow-y-auto text-sm">
            {item.entries.map((e, i) => (
              <li key={i} className={e.kind === "reply" ? "ms-4" : ""}>
                <span className="text-xs uppercase text-ink-mute">{e.kind}</span>{" "}
                <b dir="auto">{e.author || "?"}</b> <span dir="auto">{e.text}</span>
                {e.image_text && <span className="block text-xs text-ink-soft" dir="auto">🖼 {e.image_text}</span>}
              </li>
            ))}
          </ol>
          <p className="text-xs text-ink-mute">
            {t("adm.scannerReview.why")} {item.reason}
            {item.confidence != null && ` (${Math.round(item.confidence * 100)} %)`}
          </p>
          <div>
            <input className="field w-full text-sm" placeholder={t("adm.scannerReview.search")}
                   value={filter} onChange={(e) => setFilter(e.target.value)} />
            <div className="mt-2 flex flex-wrap gap-2">
              {[...new Set([...chosen, ...shown.map((b) => b.name)])].map((n) => {
                const b = brands.find((x) => x.name === n);
                return (
                  <label key={n} className={`cursor-pointer rounded border px-2 py-1 text-xs ${chosen.includes(n) ? "border-brand bg-brand/10" : "border-line"}`}>
                    <input type="checkbox" className="me-1" checked={chosen.includes(n)} onChange={() => toggle(n)} />
                    {n}{b ? ` · ${t("adm.scannerReview.orgs", { n: b.organisations })}` : ""}
                  </label>
                );
              })}
            </div>
          </div>
          <ErrorBanner error={decide.error} />
          <div className="flex flex-wrap gap-2">
            <Button disabled={!chosen.length || decide.isPending} onClick={() => decide.mutate(false)}>
              {t("adm.scannerReview.deliver", { n: chosen.length })}
            </Button>
            <Button variant="ghost" disabled={decide.isPending}
                    onClick={() => { if (window.confirm(t("adm.scannerReview.discardConfirm"))) decide.mutate(true); }}>
              {t("adm.scannerReview.discard")}
            </Button>
          </div>
        </div>
      </div>
    </Card>
  );
}

// 2026-12-03: discovery candidates the platform agents decide on (clients never see them).
// Public groups are followed automatically; Facebook Pages and Instagram accounts wait here
// because their address cannot be told apart from a personal profile's.
function SocialQueue() {
  const { t, fmtDate } = useI18n();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["admin-queue"], queryFn: () => api.get<SourceSuggestion[]>("/admin/social/suggestions?limit=200") });
  const decide = useMutation({
    mutationFn: ({ s, action, mode }: { s: SourceSuggestion; action: "accept" | "dismiss"; mode?: "terms" | "brand" }) =>
      api.post(`/admin/tenants/${s.tenant_id}/suggestions/${s.id}/${action}`, action === "accept" ? { match_mode: mode } : {}),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin-queue"] }),
  });
  return (
    <section className="space-y-3">
      <h2 className="text-lg font-semibold">{t("adm.social.title")}{q.data ? ` (${q.data.length})` : ""}</h2>
      <p className="max-w-3xl text-sm text-ink-soft">{t("adm.social.intro")}</p>
      <ErrorBanner error={q.error ?? decide.error} />
      {q.isLoading && <Spinner />}
      {q.data?.length === 0 && <p className="text-sm text-ink-mute">{t("adm.social.none")}</p>}
      {q.data && q.data.length > 0 && (
        <Card>
          <ul className="-my-3 divide-y divide-line">
            {q.data.map((s) => (
              <li key={s.id} className="py-3 text-sm">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge>{t(`social.kind.${s.kind}`)}</Badge>
                  <a href={s.url} target="_blank" rel="noopener noreferrer nofollow" className="font-medium hover:underline" dir="auto">
                    {s.title || s.url.replace(/^https:\/\/www\./, "")}
                  </a>
                  <span className="text-xs text-ink-mute">{t("coverage.hits", { n: s.hits })} · {s.terms.join(", ")}</span>
                </div>
                <p className="mt-1 text-xs text-ink-soft">
                  <Link className="text-brand hover:underline" href={`/admin/tenants/${s.tenant_id}`}>{s.tenant_name}</Link>
                  {" · "}{s.brand_name} · {s.project_name} · {fmtDate(s.first_seen_at)}
                </p>
                {s.snippet && <p className="mt-1 line-clamp-2 text-xs text-ink-soft" dir="auto">{s.snippet}</p>}
                <p className="mt-1 text-xs text-signal-warn">{t("adm.social.check")}</p>
                <p className="mt-2 flex flex-wrap gap-3 text-xs">
                  <button className="text-brand hover:underline" disabled={decide.isPending}
                          onClick={() => decide.mutate({ s, action: "accept", mode: "terms" })}>{t("coverage.followTerms")}</button>
                  <button className="text-brand hover:underline" disabled={decide.isPending}
                          onClick={() => decide.mutate({ s, action: "accept", mode: "brand" })}>{t("coverage.followAll")}</button>
                  <button className="text-ink-soft hover:underline" disabled={decide.isPending}
                          onClick={() => decide.mutate({ s, action: "dismiss" })}>{t("coverage.dismiss")}</button>
                </p>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </section>
  );
}
