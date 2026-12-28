"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { useI18n } from "@/components/providers";
import { Badge, Card, ErrorBanner, Spinner } from "@/components/ui";
import { api, type AdminTenantRow, type PlatformStats } from "@/lib/api";
import { fmtDay, fmtMoney } from "@/lib/billing";
import type { MessageKey } from "@/lib/i18n";
import { useStaffCan } from "@/lib/session";

function money(m: Record<string, number> | null, locale: "fr" | "ar" | "en") {
  const e = Object.entries(m ?? {});
  return e.length ? e.map(([c, v]) => fmtMoney(v, c, locale)).join(" · ") : "—";
}

const COLUMNS = ["org", "plan", "status", "members", "brands", "mentions", "ai", "invoices"];
const COMMERCIAL = ["org", "plan", "status", "invoices"];

/** Platform figures; `commercial` keeps subscriptions and revenue only. */
export function StatTiles({ commercial = false }: { commercial?: boolean }) {
  const { t, locale, fmtNum } = useI18n();
  const commerce = useStaffCan("subscriptions:read");
  const s = useQuery({ queryKey: ["admin", "stats"], queryFn: () => api.get<PlatformStats>("/admin/stats") });
  if (s.error) return <ErrorBanner error={s.error} />;
  if (!s.data) return <Spinner />;
  const st = s.data;
  const sales: [string, string][] = [
    [t("adm.active"), String((st.subscriptions?.active ?? 0) + (st.subscriptions?.past_due ?? 0))],
    [t("adm.trialing"), String(st.subscriptions?.trialing ?? 0)],
    [t("adm.requests"), String(st.pending_requests ?? 0)],
    [t("adm.outstanding"), money(st.outstanding, locale)],
    [t("adm.paid30"), money(st.paid_last_30d, locale)],
  ];
  const tiles = commercial ? sales : [
    [t("adm.tenants"), String(st.tenants)], [t("adm.users"), String(st.users)], ...(commerce ? sales : []),
    ...(st.usage_month ? [[t("adm.mentionsMonth"), fmtNum(st.usage_month.mentions_collected ?? 0)]] : []),
  ];
  return (
    <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
      {tiles.map(([k, v]) => (
        <div key={k} className="card p-4">
          <p className="text-xs text-ink-mute">{k}</p>
          <p className="mt-1 text-lg font-semibold tabular-nums">{v}</p>
        </div>
      ))}
    </div>
  );
}

const useTenants = () => useQuery({ queryKey: ["admin", "tenants"], queryFn: () => api.get<AdminTenantRow[]>("/admin/tenants") });

/** Every organisation; `commercial` shows the subscription columns only. */
export function OrganizationsTable({ title, commercial = false }: { title: string; commercial?: boolean }) {
  const { t, locale, fmtNum } = useI18n();
  const commerce = useStaffCan("subscriptions:read");
  const technical = useStaffCan("agents:manage");
  const ai = !commercial && (commerce || technical);
  const columns = (commercial ? COMMERCIAL : COLUMNS).filter((c) => (c !== "invoices" || commerce) && (c !== "ai" || ai));
  const rows = useTenants();
  const [q, setQ] = useState("");
  if (rows.error) return <ErrorBanner error={rows.error} />;
  if (!rows.data) return <Spinner />;
  const list = rows.data.filter((r) => !q || `${r.name} ${r.slug}`.toLowerCase().includes(q.toLowerCase()));
  return (
    <Card title={title} action={
      <input className="field !w-48" placeholder={t("common.search")} aria-label={t("common.search")} value={q} onChange={(e) => setQ(e.target.value)} />}>
      <div className="-mx-5 -my-5 overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-xs text-ink-mute">
            <tr className="border-b border-line">
              {columns.map((h) =>
                <th key={h} className="px-4 py-2 text-start font-medium">{t(`adm.col.${h}` as MessageKey)}</th>)}
            </tr>
          </thead>
          <tbody>
            {list.map((r) => (
              <tr key={r.tenant_id} className="border-b border-line last:border-0 hover:bg-paper-sunk/50">
                <td className="px-4 py-2">
                  <Link className="font-medium text-brand hover:underline" href={`/admin/organizations/${r.tenant_id}`}>{r.name}</Link>
                  {r.pending_request && <span className="ms-2"><Badge tone="warn">{t("adm.request")}</Badge></span>}
                  <p className="text-xs text-ink-mute">{fmtDay(r.created_at, locale)}</p>
                </td>
                <td className="px-4 py-2">{r.plan_name}</td>
                <td className="px-4 py-2">
                  <Badge tone={r.status === "active" ? "brand" : r.status === "trialing" ? "neutral" : "neg"}>{t(`bill.st.${r.status}` as MessageKey)}</Badge>
                  {r.status === "trialing" && r.trial_ends_at && <p className="text-xs text-ink-mute">{fmtDay(r.trial_ends_at, locale)}</p>}
                </td>
                {!commercial && <td className="px-4 py-2 tabular-nums">{r.members}</td>}
                {!commercial && <td className="px-4 py-2 tabular-nums">{r.brands}</td>}
                {!commercial && <td className="px-4 py-2 tabular-nums">{fmtNum(r.mentions_month)}</td>}
                {ai && <td className="px-4 py-2 tabular-nums">{fmtNum(r.ai_calls_month ?? 0)}</td>}
                {commerce && <td className="px-4 py-2 tabular-nums">{r.open_invoices}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

/** Plan requests waiting for a decision (taken in the organisation's sheet). */
export function PendingRequests() {
  const { t } = useI18n();
  const commerce = useStaffCan("subscriptions:read");
  const rows = useTenants();
  if (!commerce) return null;
  if (rows.error) return <ErrorBanner error={rows.error} />;
  if (!rows.data) return <Spinner />;
  const list = rows.data.filter((r) => r.pending_request);
  return (
    <Card title={t("adm.requests")}>
      {list.length === 0 ? <p className="text-sm text-ink-mute">{t("adm.noRequests")}</p> : (
        <ul className="divide-y divide-line text-sm">
          {list.map((r) => (
            <li key={r.tenant_id} className="flex flex-wrap items-center justify-between gap-2 py-2">
              <Link className="font-medium text-brand hover:underline" href={`/admin/organizations/${r.tenant_id}`}>{r.name}</Link>
              <span className="text-xs text-ink-soft">{r.plan_name}</span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
