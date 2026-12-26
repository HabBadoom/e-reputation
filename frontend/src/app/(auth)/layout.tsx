"use client";

import { LangSwitcher } from "@/components/ui";
import { useI18n } from "@/components/providers";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  const { t } = useI18n();
  return (
    <div className="grid min-h-screen lg:grid-cols-[1fr_1.1fr]">
      <aside className="relative hidden flex-col justify-between overflow-hidden bg-nav p-10 text-white lg:flex">
        {/* volt glow: the startup signature */}
        <div aria-hidden className="pointer-events-none absolute -bottom-40 -start-40 h-[28rem] w-[28rem] rounded-full bg-volt/20 blur-3xl" />
        <div className="relative inline-flex items-center gap-2 text-lg font-semibold tracking-tight">
          <span className="h-2.5 w-2.5 rounded-full bg-volt shadow-[0_0_12px_#b6ff3b]" aria-hidden />
          <span>Ayn<span className="text-volt">Pulse</span></span>
        </div>
        <div className="relative">
          <p className="max-w-sm text-3xl font-medium leading-snug">{t("app.tagline")}</p>
          <p className="mt-6 font-mono text-sm text-volt/70" dir="auto">
            bzaf · بزاف · bezzaf — 3jebni · عجبني
          </p>
        </div>
        <p className="relative text-xs text-white/40">© {new Date().getFullYear()}</p>
      </aside>
      <main className="flex flex-col">
        <div className="flex justify-end p-4"><LangSwitcher /></div>
        <div className="flex flex-1 items-center justify-center px-6 pb-16">
          <div className="w-full max-w-sm">{children}</div>
        </div>
      </main>
    </div>
  );
}
