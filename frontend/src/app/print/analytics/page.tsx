"use client";

// Printable report (PDF through the browser's "Save as PDF"), in white label: the client's
// organization and brand, the period, the five tabs one after the other, no buttons, no menus,
// no AynPulse chrome. Opens the print dialog once every chart has its data.
import { useIsFetching } from "@tanstack/react-query";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useRef } from "react";
import { AudienceTab } from "@/components/analytics/AudienceTab";
import { CompetitionTab } from "@/components/analytics/CompetitionTab";
import { CrisisTab } from "@/components/analytics/CrisisTab";
import { ExecutiveTab } from "@/components/analytics/ExecutiveTab";
import { InsightsTab } from "@/components/analytics/InsightsTab";
import { PressTab } from "@/components/analytics/PressTab";
import { SentimentTab } from "@/components/analytics/SentimentTab";
import { useI18n } from "@/components/providers";
import { parseFilters } from "@/lib/analytics/filters";
import { TABS, type TabKey } from "@/lib/analytics/types";
import type { MessageKey } from "@/lib/i18n";
import { useMe } from "@/lib/session";

export default function PrintPage() {
  return <Suspense fallback={null}><Report /></Suspense>;
}

const noDrill = () => undefined;

function Report() {
  const { t, fmtDate, locale } = useI18n();
  const sp = useSearchParams();
  const filters = useMemo(() => parseFilters(sp), [sp]);
  const me = useMe();
  const fetching = useIsFetching();
  const printed = useRef(false);

  useEffect(() => {
    if (printed.current || fetching > 0 || !me.data) return;
    const id = setTimeout(() => { printed.current = true; window.print(); }, 2500);   // charts drawn
    return () => clearTimeout(id);
  }, [fetching, me.data]);

  const period = filters.period === "custom" && filters.start && filters.end
    ? `${filters.start} → ${filters.end}` : t(`an.p.${filters.period}` as MessageKey);
  const section = (k: TabKey) => {
    const props = { filters: { ...filters, tab: k }, onDrill: noDrill };
    return k === "executive" ? <ExecutiveTab {...props} /> : k === "sentiment" ? <SentimentTab {...props} />
      : k === "competition" ? <CompetitionTab {...props} /> : k === "crisis" ? <CrisisTab {...props} />
      : k === "press" ? <PressTab {...props} print /> : k === "insights" ? <InsightsTab {...props} print />
      : <AudienceTab {...props} />;
  };
  return (
    <div className="print-report mx-auto max-w-[1100px] space-y-8 bg-paper p-8">
      <header className="flex items-end justify-between border-b-2 border-ink pb-3">
        <div>
          <p className="text-sm text-ink-mute">{me.data?.tenant.name}</p>
          <h1 className="text-2xl font-semibold">{t("an.reportTitle")}</h1>
          <p className="text-sm text-ink-soft">{t("an.period")} : {period}</p>
        </div>
        <p className="text-xs text-ink-mute">{t("an.generated", { date: fmtDate(new Date().toISOString()) })}</p>
      </header>
      <p className="no-print text-sm text-ink-mute">{t("an.printHint")}</p>
      {TABS.map((k) => (
        <section key={k} className="print-section space-y-4" lang={locale}>
          <h2 className="border-b border-line pb-1 text-lg font-semibold">{t(`an.tab.${k}` as MessageKey)}</h2>
          {section(k)}
        </section>
      ))}
    </div>
  );
}
