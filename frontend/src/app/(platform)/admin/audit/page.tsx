"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { PageHead } from "@/components/admin/page-head";
import { useI18n } from "@/components/providers";
import { Button, ErrorBanner, Spinner } from "@/components/ui";
import { api, type AdminTenantRow, type AuditEntry, type Page } from "@/lib/api";

const PAGE = 50;
const GROUPS = ["platform", "auth", "member", "invitation", "brand", "ai", "tenant"] as const;   // first part of the action code

export default function AuditPage() {
  const { t, fmtDate } = useI18n();
  const [offset, setOffset] = useState(0);
  const [org, setOrg] = useState("");
  const [group, setGroup] = useState("");
  const orgs = useQuery({ queryKey: ["admin", "tenants"], queryFn: () => api.get<AdminTenantRow[]>("/admin/tenants") });
  const pick = (set: (v: string) => void) => (e: { target: { value: string } }) => { set(e.target.value); setOffset(0); };
  const q = useQuery({
    queryKey: ["audit", offset, org, group],
    queryFn: () => api.get<Page<AuditEntry>>(`/admin/audit-logs?limit=${PAGE}&offset=${offset}${org && `&tenant_id=${org}`}${group && `&action=${group}`}`),
    placeholderData: keepPreviousData,
  });
  if (q.isLoading) return <Spinner />;
  if (q.error || !q.data) return <ErrorBanner error={q.error} />;
  return (
    <div className="space-y-6">
      <PageHead title="audit.title" help="audit.help" />
      <div className="flex flex-wrap gap-3">
        <label><span className="label">{t("adm.col.org")}</span>
          <select className="field w-auto max-w-full" value={org} onChange={pick(setOrg)}>
            <option value="">{t("audit.allOrgs")}</option>
            {orgs.data?.map((o) => <option key={o.tenant_id} value={o.tenant_id}>{o.name}</option>)}
          </select></label>
        <label><span className="label">{t("audit.action")}</span>
          <select className="field w-auto max-w-full" value={group} onChange={pick(setGroup)}>
            <option value="">{t("audit.allActions")}</option>
            {GROUPS.map((g) => <option key={g} value={`${g}.`}>{t(`audit.g.${g}`)}</option>)}
          </select></label>
      </div>
      <div className="card overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b border-line text-start text-xs uppercase tracking-wide text-ink-mute">
            <tr>
              <th className="px-4 py-2 text-start font-medium">{t("audit.when")}</th>
              <th className="px-4 py-2 text-start font-medium">{t("adm.col.org")}</th>
              <th className="px-4 py-2 text-start font-medium">{t("audit.action")}</th>
              <th className="px-4 py-2 text-start font-medium">{t("audit.actor")}</th>
              <th className="px-4 py-2 text-start font-medium">IP</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {q.data.items.length === 0 && <tr><td className="px-4 py-6 text-center text-ink-mute" colSpan={5}>{t("audit.none")}</td></tr>}
            {q.data.items.map((e) => (
              <tr key={e.id}>
                <td className="whitespace-nowrap px-4 py-2 text-ink-soft">{fmtDate(e.created_at)}</td>
                <td className="px-4 py-2" dir="auto">{e.tenant_name}</td>
                <td className="px-4 py-2"><code className="font-mono text-xs">{e.action}</code></td>
                <td className="px-4 py-2" dir="ltr">{e.actor_email ?? "—"}</td>
                <td className="px-4 py-2 font-mono text-xs text-ink-mute" dir="ltr">{e.ip ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex gap-2">
        <Button variant="ghost" disabled={offset === 0} onClick={() => setOffset(offset - PAGE)}><span className="flip-rtl">←</span></Button>
        <Button variant="ghost" disabled={offset + PAGE >= q.data.total} onClick={() => setOffset(offset + PAGE)}><span className="flip-rtl">→</span></Button>
      </div>
    </div>
  );
}
