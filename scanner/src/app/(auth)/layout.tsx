"use client";

import { LangSwitcher } from "@/components/ui";
import { useI18n } from "@/components/providers";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  const { t } = useI18n();
  return (
    <div className="grid min-h-screen lg:grid-cols-[1fr_1.1fr]">
      <aside className="relative hidden flex-col justify-between overflow-hidden bg-nav p-10 text-white lg:flex">
        <div aria-hidden className="pointer-events-none absolute -bottom-40 -start-40 h-[28rem] w-[28rem] rounded-full bg-volt/20 blur-3xl" />
        <div className="relative inline-flex items-center gap-2 font-display text-lg font-bold tracking-tight">
          <span className="h-2.5 w-2.5 rounded-full bg-volt shadow-[0_0_12px_#b6ff3b]" aria-hidden />
          {t("app.name")}
        </div>
        <div className="relative">
          <p className="max-w-sm font-display text-3xl font-bold leading-snug">{t("app.tagline")}</p>
          <p className="mt-6 max-w-sm text-sm text-white/60">{t("app.promise")}</p>
        </div>
        <p className="relative text-xs text-white/40">© {new Date().getFullYear()}</p>
      </aside>
      <main className="flex flex-col">
        <div className="flex items-center justify-between p-4">
          <span className="inline-flex items-center gap-1.5 font-display text-sm font-bold lg:invisible">
            <span className="h-2 w-2 rounded-full bg-volt shadow-[0_0_8px_#b6ff3b]" aria-hidden />{t("app.name")}
          </span>
          <LangSwitcher />
        </div>
        <div className="flex flex-1 items-center justify-center px-6 pb-16">
          <div className="w-full max-w-sm">{children}</div>
        </div>
      </main>
    </div>
  );
}
