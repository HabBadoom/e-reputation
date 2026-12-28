"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { useI18n } from "@/components/providers";
import { NavIcon } from "@/components/nav-icons";
import { LangSwitcher, ThemeSwitcher } from "@/components/ui";
import { api, ApiError, type Me } from "@/lib/api";
import type { MessageKey } from "@/lib/i18n";
import { isActive, type NavSection } from "@/lib/navigation";
import { useMe } from "@/lib/session";

// Frame shared by the two spaces: the client workspace ((app)/layout) and the administration
// console ((platform)/layout). Each one gives its own menu and header.

/** Wordmark: "Ayn" + a pulsing volt dot + "Pulse". */
function Logo({ admin }: { admin: boolean }) {
  return (
    <span className="inline-flex items-center gap-1.5 font-display text-lg font-bold tracking-tight text-white">
      <span className="relative inline-flex h-2.5 w-2.5" aria-hidden>
        <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-volt opacity-60 motion-reduce:hidden" />
        <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-volt shadow-[0_0_10px_#b6ff3b]" />
      </span>
      <span>Ayn<span className="text-volt">Pulse</span></span>
      {admin && <span className="rounded-full bg-volt px-2 py-0.5 font-sans text-[10px] font-semibold uppercase tracking-wide text-volt-ink">Admin</span>}
    </span>
  );
}

/** The signed-in person; goes to the sign-in page when the session has ended. */
export function useSignedIn(): Me | undefined {
  const me = useMe();
  const path = usePathname();
  const router = useRouter();
  useEffect(() => {
    if (me.error instanceof ApiError && me.error.status === 401) {
      router.replace(`/login?next=${encodeURIComponent(path)}`);
    }
  }, [me.error, path, router]);
  return me.data;
}

export function useLogout() {
  const router = useRouter();
  const qc = useQueryClient();
  return async () => {
    await api.post("/auth/logout").catch(() => undefined);
    qc.clear();
    router.replace("/login");
  };
}

/** A page of this space that the person's role does not include. */
export function NoAccess() {
  const { t } = useI18n();
  return (
    <div className="card mx-auto max-w-md space-y-2 p-8 text-center">
      <h1 className="text-xl font-semibold">{t("access.role.title")}</h1>
      <p className="text-sm text-ink-soft">{t("access.role.text")}</p>
    </div>
  );
}

export function Shell({ sections, home, email, header, bell, banner, other, admin = false, children }: {
  sections: NavSection[]; home: string; email: string;
  header?: ReactNode;                                   // above the menu (organisation, space)
  bell?: ReactNode; banner?: ReactNode;
  other?: { href: string; key: MessageKey };            // the other space, for AynPulse staff
  admin?: boolean; children: ReactNode;
}) {
  const { t } = useI18n();
  const path = usePathname();
  const logout = useLogout();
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

  // One menu for both layouts: the side bar (computer) and the drawer (phone).
  const menu = (
    <>
        {header}
        <nav className="min-h-0 flex-1 space-y-0.5 overflow-y-auto overscroll-contain p-3">
          {sections.map((sec, i) => (
            <div key={sec.id} role="group" aria-labelledby={`nav-${sec.id}`}
                 className={i ? "pt-3" : ""}>
              <p id={`nav-${sec.id}`} className="px-3 pb-1 text-[11px] font-semibold uppercase tracking-wider text-nav-text/90">{t(sec.title)}</p>
              {sec.items.map((n) => {
                const active = isActive(path, n);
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
            </div>
          ))}
        </nav>
        <div className="space-y-3 border-t border-nav-line p-3">
          {other && (
            <Link href={other.href} className="flex items-center gap-2.5 rounded border border-nav-line px-3 py-2.5 text-sm text-white hover:border-volt hover:text-volt md:py-1.5">
              <NavIcon href={other.href} /> {t(other.key)}
            </Link>
          )}
          <ThemeSwitcher />
          <LangSwitcher onNav />
          <div className="flex items-center justify-between gap-3 px-1 text-sm md:text-xs">
            <span className="truncate" dir="ltr" title={email}>{email}</span>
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
          <Logo admin={admin} />
          {bell}
        </div>
        {menu}
      </aside>
      {open && (
        <div className="fixed inset-0 z-50 md:hidden" role="dialog" aria-modal="true" aria-label={t("nav.menu")}>
          <div className="absolute inset-0 bg-black/60" onClick={() => setOpen(false)} aria-hidden />
          <div className="absolute inset-y-0 start-0 flex h-dvh w-[85%] max-w-xs flex-col border-e border-nav-line bg-nav text-nav-text shadow-2xl"
               onClick={(e) => { if ((e.target as HTMLElement).closest("a")) setOpen(false); }}>
            <div className="flex items-center justify-between border-b border-nav-line px-5 py-3">
              <Logo admin={admin} />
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
          <Link href={home}><Logo admin={admin} /></Link>
          <span className="inline-flex h-10 w-10 items-center justify-center">
            {bell}
          </span>
        </header>
        {banner}
        <main className="relative mx-auto max-w-6xl p-4 md:p-8">{children}</main>
      </div>
    </div>
  );
}
