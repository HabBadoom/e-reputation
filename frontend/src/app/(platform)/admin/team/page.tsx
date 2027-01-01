"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { PageHead } from "@/components/admin/page-head";
import { useI18n } from "@/components/providers";
import { Badge, Button, Card, ErrorBanner, Field, Spinner } from "@/components/ui";
import { api, type PlatformRole, type StaffList } from "@/lib/api";

/** AynPulse team: who may use the console, and for what. Super administrators only. */
export default function StaffPage() {
  const { t, fmtDate } = useI18n();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["admin", "staff"], queryFn: () => api.get<StaffList>("/admin/staff") });
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<PlatformRole>("support");
  const set = useMutation({
    mutationFn: (v: { email: string; role: PlatformRole | null }) => api.post<StaffList>("/admin/staff", v),
    onSuccess: (d) => { qc.setQueryData(["admin", "staff"], d); setEmail(""); },
  });
  const d = q.data;
  return (
    <div className="space-y-6">
      <PageHead title="nav.a.team" help="staff.help" />
      <ErrorBanner error={q.error ?? set.error} />
      {!d ? !q.error && <Spinner /> : <>
        <Card title={t("staff.members")}>
          <ul className="-my-2 divide-y divide-line">
            {d.items.map((p) => (
              <li key={p.user_id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <div className="min-w-0">
                  <p className="flex flex-wrap items-center gap-2 text-sm font-medium">{p.full_name}
                    {!p.mfa_enabled && <Badge tone="warn">{t("staff.noMfa")}</Badge>}</p>
                  <p className="break-all text-xs text-ink-mute"><span dir="ltr">{p.email}</span>{p.last_login_at && ` · ${fmtDate(p.last_login_at)}`}</p>
                </div>
                {p.platform_role === "super_admin" ? <Badge tone="brand">{t("staff.role.super_admin")}</Badge> : (
                  <div className="flex flex-wrap items-center gap-2">
                    <select className="field w-auto" value={p.platform_role} disabled={set.isPending} aria-label={t("team.role")}
                            onChange={(e) => set.mutate({ email: p.email, role: e.target.value as PlatformRole })}>
                      {d.assignable.map((r) => <option key={r} value={r}>{t(`staff.role.${r}`)}</option>)}
                    </select>
                    <Button variant="danger" disabled={set.isPending}
                            onClick={() => confirm(t("staff.removeConfirm", { email: p.email })) && set.mutate({ email: p.email, role: null })}>{t("team.remove")}</Button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </Card>
        <Card title={t("staff.add")}>
          <form className="flex flex-wrap items-end gap-2" onSubmit={(e) => { e.preventDefault(); set.mutate({ email, role }); }}>
            <div className="min-w-56 flex-1">
              <Field label={t("auth.email")} type="email" dir="ltr" required value={email} onChange={(e) => setEmail(e.target.value)} />
            </div>
            <label><span className="label">{t("team.role")}</span>
              <select className="field" value={role} onChange={(e) => setRole(e.target.value as PlatformRole)}>
                {d.assignable.map((r) => <option key={r} value={r}>{t(`staff.role.${r}`)}</option>)}
              </select></label>
            <Button type="submit" disabled={set.isPending}>{t("common.add")}</Button>
          </form>
          <p className="mt-3 text-xs text-ink-mute">{t("staff.addHelp")}</p>
        </Card>
        <Card title={t("staff.roles")}>
          <dl className="space-y-3 text-sm">
            {(Object.keys(d.roles) as PlatformRole[]).map((r) => (
              <div key={r}><dt className="font-medium">{t(`staff.role.${r}`)}</dt><dd className="text-ink-soft">{t(`staff.does.${r}`)}</dd></div>
            ))}
          </dl>
        </Card>
      </>}
    </div>
  );
}
