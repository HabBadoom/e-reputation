"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useI18n } from "@/components/providers";
import { LangSwitcher, ThemeSwitcher } from "@/components/ui";
import { api, type ScannerMe } from "@/lib/api";

const NAV = [
  { href: "/collect", key: "nav.collect" },
  { href: "/history", key: "nav.history" },
] as const;

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const { t } = useI18n();
  const pathname = usePathname();
  const router = useRouter();
  const me = useQuery({ queryKey: ["me"], queryFn: () => api.get<ScannerMe>("/auth/me"), staleTime: 60_000 });
  const logout = useMutation({
    mutationFn: () => api.post("/auth/logout"),
    onSettled: () => router.replace("/login"),
  });

  return (
    <div className="min-h-screen">
      <header className="border-b border-nav-line bg-nav text-nav-text">
        <div className="mx-auto flex max-w-4xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
          <Link href="/collect" className="inline-flex items-center gap-1.5 font-display text-lg font-bold tracking-tight text-white">
            <span className="relative inline-flex h-2.5 w-2.5" aria-hidden>
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-volt opacity-60 motion-reduce:hidden" />
              <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-volt shadow-[0_0_10px_#b6ff3b]" />
            </span>
            <span>Ayn<span className="text-volt">Pulse</span></span>
            <span className="ms-1 rounded-full border border-volt/50 px-2 py-0.5 font-sans text-[11px] font-semibold uppercase tracking-wider text-volt">Scanner</span>
          </Link>
          <nav className="flex gap-1 text-sm">
            {NAV.map((n) => (
              <Link key={n.href} href={n.href}
                    aria-current={pathname.startsWith(n.href) ? "page" : undefined}
                    className={`rounded-full px-3 py-1.5 ${pathname.startsWith(n.href)
                      ? "bg-volt font-semibold text-volt-ink" : "hover:bg-nav-hover hover:text-white"}`}>
                {t(n.key)}
              </Link>
            ))}
          </nav>
          <div className="ms-auto flex items-center gap-3 text-sm">
            {me.data && (
              <span className="hidden text-white sm:inline">
                {me.data.full_name}
              </span>
            )}
            <ThemeSwitcher />
            <LangSwitcher onNav />
            <button className="text-volt hover:underline" onClick={() => logout.mutate()}>
              {t("auth.logout")}
            </button>
          </div>
        </div>
      </header>
      <main className="mx-auto min-w-0 max-w-4xl px-4 py-6 sm:py-8">{children}</main>
    </div>
  );
}
