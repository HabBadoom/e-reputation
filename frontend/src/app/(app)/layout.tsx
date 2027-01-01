"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";
import { useI18n } from "@/components/providers";
import { NoAccess, Shell, useSignedIn } from "@/components/shell";
import { Spinner } from "@/components/ui";
import { api, type AlertSummary } from "@/lib/api";
import { CLIENT_NAV, clientHome, clientMenu, mayOpen } from "@/lib/navigation";

/** Open alerts counter, refreshed every minute. */
function AlertBell() {
  const { t } = useI18n();
  const q = useQuery({
    queryKey: ["alerts-summary"],
    queryFn: () => api.get<AlertSummary>("/alerts/summary"),
    refetchInterval: 60_000,
  });
  const n = q.data?.open ?? 0;
  const urgent = (q.data?.by_severity.CRITICAL ?? 0) + (q.data?.by_severity.HIGH ?? 0) > 0;
  return (
    <Link href="/alerts" aria-label={t("bell.label", { n })}
          className="relative inline-flex h-8 w-8 items-center justify-center rounded text-nav-text hover:bg-nav-hover hover:text-white">
      <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden>
        <path d="M6 16V11a6 6 0 1 1 12 0v5l1.5 2h-15L6 16Z" strokeLinejoin="round" />
        <path d="M10 20a2 2 0 0 0 4 0" strokeLinecap="round" />
      </svg>
      {n > 0 && (
        <span className={`absolute -end-1 -top-1 min-w-[18px] rounded-full px-1 text-center text-[11px] font-semibold leading-[18px] text-paper-raised ${urgent ? "bg-signal-neg" : "bg-signal-warn"}`}>
          {n > 99 ? "99+" : n}
        </span>
      )}
    </Link>
  );
}

function UnverifiedBanner() {
  const { t } = useI18n();
  const resend = useMutation({ mutationFn: () => api.post("/auth/email/resend") });
  return (
    <div role="status" className="flex flex-wrap items-center justify-between gap-2 border-b border-signal-warn/30 bg-signal-warn/10 px-4 py-2 text-sm text-signal-warn md:px-8">
      <span>{t("banner.unverified")}</span>
      {resend.isSuccess ? <span>{t("banner.resent")}</span> : (
        <button className="font-medium underline" disabled={resend.isPending} onClick={() => resend.mutate()}>
          {t("banner.resend")}
        </button>
      )}
    </div>
  );
}

/** Client workspace. */
export default function AppLayout({ children }: { children: React.ReactNode }) {
  const { t } = useI18n();
  const router = useRouter();
  const qc = useQueryClient();
  const path = usePathname();
  const u = useSignedIn();
  const home = u ? clientHome(u.permissions) : "/dashboard";
  const elsewhere = path === "/dashboard" && home !== path;      // links that lead to "home"
  useEffect(() => { if (elsewhere) router.replace(home); }, [elsewhere, home, router]);
  if (!u || elsewhere) return <Spinner />;

  async function switchTenant(id: string) {
    await api.post("/auth/switch-tenant", { tenant_id: id });
    qc.clear();
    router.replace("/dashboard");
    router.refresh();
  }
  const header = (
        <div className="border-b border-nav-line px-3 py-3">
          {u.tenants.length > 1 ? (
            <select className="w-full rounded border border-nav-line bg-nav-hover px-2 py-2 text-base text-white focus:border-volt md:py-1.5 md:text-sm focus:outline-none"
                    value={u.tenant.id} onChange={(e) => switchTenant(e.target.value)} aria-label="Organization">
              {u.tenants.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
            </select>
          ) : (
            <p className="truncate px-2 text-sm font-medium text-white">{u.tenant.name}</p>
          )}
          <p className="mt-1 px-2 text-xs">{t(`role.${u.tenant.role}`)}</p>
        </div>
  );
  return (
    <Shell sections={clientMenu(u.permissions)} home={home} email={u.email} header={header}
           bell={u.permissions.includes("alerts:read") && <AlertBell />}
           banner={!u.email_verified && <UnverifiedBanner />}
           other={u.is_platform_admin ? { href: "/admin", key: "nav.admin" } : undefined}>
      {mayOpen(CLIENT_NAV, path, u.permissions) ? children : <NoAccess />}
    </Shell>
  );
}
