"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useI18n } from "@/components/providers";
import { NoAccess, Shell, useLogout, useSignedIn } from "@/components/shell";
import { Button, ErrorBanner, Spinner } from "@/components/ui";
import { usePathname } from "next/navigation";
import { api, ApiError, type PlatformStats } from "@/lib/api";
import { ADMIN_NAV, adminMenu, clientHome, mayOpen } from "@/lib/navigation";

function Refused({ kind }: { kind: "denied" | "mfa" }) {
  const { t } = useI18n();
  const logout = useLogout();
  return (
    <main className="flex min-h-screen items-center justify-center p-6">
      <div className="card max-w-md space-y-4 p-8 text-center">
        <h1 className="text-2xl font-semibold">{t(`access.${kind}.title`)}</h1>
        <p className="text-sm text-ink-soft">{t(`access.${kind}.text`)}</p>
        <div className="flex flex-wrap justify-center gap-3">
          {kind === "mfa" && <Link href="/account"><Button>{t("access.mfa.cta")}</Button></Link>}
          <Link href="/dashboard"><Button variant={kind === "mfa" ? "ghost" : "primary"}>{t("access.workspace")}</Button></Link>
          <Button variant="ghost" onClick={logout}>{t("auth.logout")}</Button>
        </div>
      </div>
    </main>
  );
}

/** Administration console, AynPulse staff only. A page is drawn once the API itself has
 *  accepted the account (administrator, two-step verification); it checks every request too. */
export default function PlatformLayout({ children }: { children: React.ReactNode }) {
  const { t } = useI18n();
  const path = usePathname();
  const u = useSignedIn();
  const staff = !!u?.is_platform_admin;
  const access = useQuery({
    queryKey: ["admin", "stats"], queryFn: () => api.get<PlatformStats>("/admin/stats"), enabled: staff,
  });
  if (!u) return <Spinner />;
  if (!staff) return <Refused kind="denied" />;
  if (access.error instanceof ApiError && access.error.status === 403) {
    return <Refused kind={access.error.code === "mfa_required" ? "mfa" : "denied"} />;
  }
  if (!access.data) return access.error ? <main className="p-8"><ErrorBanner error={access.error} /></main> : <Spinner />;
  return (
    <Shell admin sections={adminMenu(u.platform_capabilities)} home="/admin" email={u.email} other={{ href: clientHome(u.permissions), key: "nav.workspace" }}
           header={
             <div className="border-b border-nav-line px-5 py-3">
               <p className="text-sm font-medium text-white">{t("adm.title")}</p>
               {u.platform_role && <p className="mt-1 text-xs">{t(`staff.role.${u.platform_role}`)}</p>}
             </div>}>
      {mayOpen(ADMIN_NAV, path, u.platform_capabilities) ? children : <NoAccess />}
    </Shell>
  );
}
