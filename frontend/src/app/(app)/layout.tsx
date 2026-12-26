"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useI18n } from "@/components/providers";
import { NavIcon } from "@/components/nav-icons";
import { LangSwitcher, Spinner, ThemeSwitcher } from "@/components/ui";
import { api, ApiError, type AlertSummary } from "@/lib/api";
import type { MessageKey } from "@/lib/i18n";
import { useMe } from "@/lib/session";

const NAV: { href: string; key: MessageKey; perm?: string }[] = [
  { href: "/dashboard", key: "nav.dashboard" },
  { href: "/brands", key: "nav.brands" },
  { href: "/monitoring", key: "nav.monitoring", perm: "monitoring:read" },
  { href: "/coverage", key: "nav.coverage", perm: "monitoring:read" },
  { href: "/mentions", key: "nav.mentions", perm: "mentions:read" },
  { href: "/analytics", key: "nav.analytics", perm: "mentions:read" },
  { href: "/alerts", key: "nav.alerts", perm: "alerts:read" },
  { href: "/reports", key: "nav.reports", perm: "reports:read" },
  { href: "/browser", key: "nav.browser", perm: "browser:read" },
  { href: "/ai-agents", key: "nav.agents", perm: "ai:read" },
  { href: "/sources", key: "nav.sources", perm: "sources:read" },
  { href: "/nlp", key: "nav.nlp" },
  { href: "/team", key: "nav.team" },
  { href: "/audit", key: "nav.audit", perm: "audit:read" },
  { href: "/billing", key: "nav.billing", perm: "billing:read" },
  { href: "/settings", key: "nav.settings" },
  { href: "/account", key: "nav.account" },
];

/** Wordmark: "Ayn" + a pulsing volt dot + "Pulse". */
function Logo() {
  return (
    <span className="inline-flex items-center gap-1.5 font-display text-lg font-bold tracking-tight text-white">
      <span className="relative inline-flex h-2.5 w-2.5" aria-hidden>
        <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-volt opacity-60 motion-reduce:hidden" />
        <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-volt shadow-[0_0_10px_#b6ff3b]" />
      </span>
      <span>Ayn<span className="text-volt">Pulse</span></span>
    </span>
  );
}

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
        <span className={`absolute -end-1 -top-1 min-w-[18px] rounded-full px-1 text-center text-[11px] font-semibold leading-[18px] text-white ${urgent ? "bg-signal-neg" : "bg-signal-warn"}`}>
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

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const { t } = useI18n();
  const me = useMe();
  const path = usePathname();
  const router = useRouter();
  const qc = useQueryClient();

  const [open, setOpen] = useState(false);          // phone: menu drawer
  useEffect(() => setOpen(false), [path]);
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    const wide = window.matchMedia("(min-width: 768px)");
    const onWide = () => { if (wide.matches) setOpen(false); };
    const before = document.body.style.overflow;
    document.body.style.overflow = "hidden";         // the page behind does not scroll
    window.addEventListener("keydown", onKey);
    wide.addEventListener("change", onWide);
    return () => {
      document.body.style.overflow = before;
      window.removeEventListener("keydown", onKey);
      wide.removeEventListener("change", onWide);
    };
  }, [open]);

  useEffect(() => {
    if (me.error instanceof ApiError && me.error.status === 401) {
      router.replace(`/login?next=${encodeURIComponent(path)}`);
    }
  }, [me.error, path, router]);

  if (!me.data) return <Spinner />;
  const u = me.data;

  async function switchTenant(id: string) {
    await api.post("/auth/switch-tenant", { tenant_id: id });
    qc.clear();
    router.replace("/dashboard");
    router.refresh();
  }
  async function logout() {
    await api.post("/auth/logout").catch(() => undefined);
    qc.clear();
    router.replace("/login");
  }

  // One menu for both layouts: the side bar (computer) and the drawer (phone).
  const menu = (
    <>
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
        <nav className="min-h-0 flex-1 space-y-0.5 overflow-y-auto overscroll-contain p-3">
          {NAV.filter((n) => !n.perm || u.permissions.includes(n.perm)).map((n) => {
            const active = path === n.href || path.startsWith(n.href + "/");
            return (
              <Link key={n.href} href={n.href} aria-current={active ? "page" : undefined}
                    className={`group relative flex items-center gap-2.5 rounded px-3 py-2.5 text-base transition-colors md:py-1.5 md:text-sm ${active
                      ? "bg-nav-hover font-medium text-white before:absolute before:inset-y-1 before:start-0 before:w-[3px] before:rounded-full before:bg-volt before:shadow-[0_0_8px_#b6ff3b]"
                      : "hover:bg-nav-hover hover:text-white"}`}>
                <span className={active ? "text-volt" : "text-nav-text group-hover:text-volt"}><NavIcon href={n.href} /></span>
                {t(n.key)}
              </Link>
            );
          })}
          {u.is_platform_admin && (
            <Link href="/admin" aria-current={path.startsWith("/admin") ? "page" : undefined}
                  className={`mt-4 flex items-center gap-2.5 rounded border-t border-nav-line px-3 pb-2.5 pt-3 text-base md:pb-1.5 md:text-sm ${path.startsWith("/admin") ? "font-medium text-volt" : "hover:bg-nav-hover hover:text-white"}`}>
              <NavIcon href="/admin" />
              {t("nav.admin")}
            </Link>
          )}
        </nav>
        <div className="space-y-3 border-t border-nav-line p-3">
          <ThemeSwitcher />
          <LangSwitcher onNav />
          <div className="flex items-center justify-between gap-3 px-1 text-sm md:text-xs">
            <span className="truncate" dir="ltr">{u.email}</span>
            <button onClick={logout} className="shrink-0 py-1 text-volt hover:underline">{t("auth.logout")}</button>
          </div>
        </div>
    </>
  );

  return (
    <div className="flex min-h-screen">
      {/* Navigation: dark in both themes (Talkwalker-like), volt (fluo green) as the signature. */}
      <aside className="sticky top-0 hidden h-screen w-60 shrink-0 flex-col border-e border-nav-line bg-nav text-nav-text md:flex">
        <div className="flex items-center justify-between border-b border-nav-line px-5 py-3.5">
          <Logo />
          {u.permissions.includes("alerts:read") && <AlertBell />}
        </div>
        {menu}
      </aside>
      {open && (
        <div className="fixed inset-0 z-50 md:hidden" role="dialog" aria-modal="true" aria-label={t("nav.menu")}>
          <div className="absolute inset-0 bg-black/60" onClick={() => setOpen(false)} aria-hidden />
          <div className="absolute inset-y-0 start-0 flex h-dvh w-[85%] max-w-xs flex-col border-e border-nav-line bg-nav text-nav-text shadow-2xl"
               onClick={(e) => { if ((e.target as HTMLElement).closest("a")) setOpen(false); }}>
            <div className="flex items-center justify-between border-b border-nav-line px-5 py-3">
              <Logo />
              <button type="button" autoFocus onClick={() => setOpen(false)} aria-label={t("common.close")}
                      className="inline-flex h-10 w-10 items-center justify-center rounded text-white hover:bg-nav-hover">
                <svg viewBox="0 0 24 24" className="h-6 w-6" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden>
                  <path d="M6 6l12 12M18 6 6 18" />
                </svg>
              </button>
            </div>
            {menu}
          </div>
        </div>
      )}
      {/* clip, not hidden: hidden would make this a scroll area and break sticky headers */}
      <div className="relative min-w-0 flex-1 overflow-x-clip">
        {/* soft volt glow behind the page header: startup touch, never over the content */}
        <div aria-hidden className="pointer-events-none absolute -top-32 end-0 h-72 w-[36rem] rounded-full bg-volt/15 blur-3xl dark:bg-volt/10" />
        <header className="sticky top-0 z-30 flex items-center justify-between gap-2 border-b border-nav-line bg-nav px-3 py-2 text-nav-text md:hidden">
          <button type="button" onClick={() => setOpen(true)} aria-label={t("nav.menu")} aria-expanded={open}
                  className="inline-flex h-10 w-10 items-center justify-center rounded text-white hover:bg-nav-hover">
            <svg viewBox="0 0 24 24" className="h-6 w-6" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden>
              <path d="M4 7h16M4 12h16M4 17h16" />
            </svg>
          </button>
          <Link href="/dashboard"><Logo /></Link>
          <span className="inline-flex h-10 w-10 items-center justify-center">
            {u.permissions.includes("alerts:read") && <AlertBell />}
          </span>
        </header>
        {!u.email_verified && <UnverifiedBanner />}
        <main className="relative mx-auto max-w-6xl p-4 md:p-8">{children}</main>
      </div>
    </div>
  );
}
