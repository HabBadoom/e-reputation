import type { ReactNode } from "react";
import { Logo } from "@/components/logo";

/** Head of the PDF reports: navy band, AynPulse logo, volt line. The report rendered by the
 *  server (backend/app/reports/render.py) follows the same drawing. */
export function ReportHeader({ kind, title, children }: { kind?: string; title: string; children?: ReactNode }) {
  return (
    <header className="rounded-xl border-b-[6px] border-volt bg-[#0b1220] px-7 pb-5 pt-6 text-white [print-color-adjust:exact]">
      <div className="flex items-center justify-between gap-3">
        <Logo still className="text-[26px]" />
        {kind && <span className="text-sm font-semibold text-volt">{kind}</span>}
      </div>
      <div className="mt-4 flex flex-wrap items-end justify-between gap-x-6 gap-y-2">
        <h1 className="text-3xl" dir="auto">{title}</h1>
        <div className="text-sm text-[#a8b3c4]">{children}</div>
      </div>
    </header>
  );
}
