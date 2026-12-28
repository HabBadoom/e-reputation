"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useI18n } from "@/components/providers";
import { Badge, Button, Card, ErrorBanner, Spinner } from "@/components/ui";
import { api, type AdminPlan } from "@/lib/api";
import { fmtMoney, parseMoney } from "@/lib/billing";
import { type MessageKey } from "@/lib/i18n";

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
              <input className="field !w-24 text-end" inputMode="numeric" placeholder="∞" aria-label={t(`plan.${k}` as MessageKey)} value={ents[k]}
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
            <input className="field !w-32" inputMode="decimal" placeholder={t("adm.amountHt")} aria-label={t("adm.amountHt")} value={price.amount}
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

export function Plans() {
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
