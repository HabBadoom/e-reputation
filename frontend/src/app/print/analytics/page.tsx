"use client";

// Printable report (PDF through the browser's "Save as PDF"), with the AynPulse identity:
// logo, the client's organization, the period, the tabs one after the other, no buttons, no
// menus. Opens the print dialog once every chart has its data.
import { useIsFetching } from "@tanstack/react-query";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import { AudienceTab } from "@/components/analytics/AudienceTab";
import { CompetitionTab } from "@/components/analytics/CompetitionTab";
import { CrisisTab } from "@/components/analytics/CrisisTab";
import { ExecutiveTab } from "@/components/analytics/ExecutiveTab";
import { InsightsTab } from "@/components/analytics/InsightsTab";
import { PressTab } from "@/components/analytics/PressTab";
import { SentimentTab } from "@/components/analytics/SentimentTab";
import { useI18n } from "@/components/providers";
import { ReportHeader } from "@/components/reports/ReportHeader";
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

  // `sections=a,b`: the tabs chosen for a custom report (all of them otherwise).
  const sections = useMemo(() => {
    const asked = (sp.get("sections") ?? "").split(",").filter((k) => (TABS as readonly string[]).includes(k));
    return asked.length ? TABS.filter((k) => asked.includes(k)) : [...TABS];
  }, [sp]);
  // `server=1`: printed to PDF by the server (Reports), which waits for `data-report-ready`.
  const server = sp.get("server") === "1";
  const [ready, setReady] = useState(false);
  useEffect(() => {
    if (printed.current || fetching > 0 || !me.data) return;
    const id = setTimeout(() => {
      printed.current = true;
      setReady(true);
      if (!server) window.print();
    }, 2500);   // charts drawn
    return () => clearTimeout(id);
  }, [fetching, me.data, server]);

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
    <div className="print-report mx-auto max-w-[1100px] space-y-8 bg-paper p-8" data-report-ready={ready ? "1" : "0"}>
      <ReportHeader kind={me.data?.tenant.name} title={t("an.reportTitle")}>
        <p>{t("an.period")} : {period}</p>
        {/* Not on the server: its clock and time zone are not the reader's. */}
        {me.data && <p>{t("an.generated", { date: fmtDate(new Date().toISOString()) })}</p>}
      </ReportHeader>
      {!server && <p className="no-print text-sm text-ink-mute">{t("an.printHint")}</p>}
      {sections.map((k) => (
        <section key={k} className="print-section space-y-4" lang={locale}>
          <h2 className="flex items-center gap-2.5 text-xl font-bold">
            <span aria-hidden className="h-5 w-1.5 rounded-full bg-volt [print-color-adjust:exact]" />{t(`an.tab.${k}` as MessageKey)}
          </h2>
          {section(k)}
        </section>
      ))}
    </div>
  );
}
