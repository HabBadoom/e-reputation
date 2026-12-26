"use client";

// Reporting & Analytics (docs/analytics.md): 5 tabs on real data, filters in the URL,
// every chart point opens its mentions. Tabs arrive phase by phase.
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useMemo, useState } from "react";
import { AudienceTab } from "@/components/analytics/AudienceTab";
import { CompetitionTab } from "@/components/analytics/CompetitionTab";
import { CrisisTab } from "@/components/analytics/CrisisTab";
import { DrilldownDrawer } from "@/components/analytics/DrilldownDrawer";
import { ExecutiveTab } from "@/components/analytics/ExecutiveTab";
import { FilterBar } from "@/components/analytics/FilterBar";
import { InsightsTab } from "@/components/analytics/InsightsTab";
import { PressTab } from "@/components/analytics/PressTab";
import { SentimentTab } from "@/components/analytics/SentimentTab";
import { ShareBar } from "@/components/analytics/ShareBar";
import { useI18n } from "@/components/providers";
import type { Drilldown } from "@/lib/analytics/drilldown";
import { parseFilters, toSearch, type PageFilters } from "@/lib/analytics/filters";
import { TABS, type TabKey } from "@/lib/analytics/types";
import { useThemeMode } from "@/lib/theme";
import type { MessageKey } from "@/lib/i18n";

export default function AnalyticsPage() {
  return (
    <Suspense fallback={null}>
      <Analytics />
    </Suspense>
  );
}

function Analytics() {
  const { t } = useI18n();
  const mode = useThemeMode();     // charts are rebuilt in the theme's colours
  const router = useRouter();
  const pathname = usePathname();
  const sp = useSearchParams();
  const filters = useMemo(() => parseFilters(sp), [sp]);
  const [drill, setDrill] = useState<{ point: Drilldown; title: string } | null>(null);

  const setFilters = useCallback((f: PageFilters) => {
    const qs = toSearch(f);
    router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
  }, [router, pathname]);
  const setTab = (tab: TabKey) => setFilters({ ...filters, tab });
  const onDrill = useCallback((point: Drilldown, title: string) => setDrill({ point, title }), []);
  const closeDrill = useCallback(() => setDrill(null), []);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">{t("an.title")}</h1>
          <p className="mt-1 text-sm text-ink-soft">{t("an.subtitle")}</p>
        </div>
        <ShareBar filters={filters} onApply={(query) => router.replace(query ? `${pathname}?${query}` : pathname, { scroll: false })} />
      </div>

      <FilterBar value={filters} onChange={setFilters} />

      <div role="tablist" aria-label={t("an.tabs")} className="flex gap-1 overflow-x-auto overflow-y-hidden border-b border-line">
        {TABS.map((k) => (
          <button key={k} role="tab" id={`tab-${k}`} aria-selected={filters.tab === k} aria-controls="analytics-panel"
                  onClick={() => setTab(k)}
                  className={`-mb-px whitespace-nowrap border-b-2 px-3 py-2 text-sm ${filters.tab === k ? "border-volt font-semibold text-ink" : "border-transparent text-ink-soft hover:text-ink"}`}>
            {t(`an.tab.${k}` as MessageKey)}
          </button>
        ))}
      </div>

      <div key={mode} id="analytics-panel" role="tabpanel" aria-labelledby={`tab-${filters.tab}`} aria-live="polite">
        {filters.tab === "executive" ? <ExecutiveTab filters={filters} onDrill={onDrill} />
          : filters.tab === "sentiment" ? <SentimentTab filters={filters} onDrill={onDrill} />
          : filters.tab === "competition" ? <CompetitionTab filters={filters} onDrill={onDrill} />
          : filters.tab === "crisis" ? <CrisisTab filters={filters} onDrill={onDrill} />
          : filters.tab === "press" ? <PressTab filters={filters} onDrill={onDrill} />
          : filters.tab === "insights" ? <InsightsTab filters={filters} onDrill={onDrill} />
          : <AudienceTab filters={filters} onDrill={onDrill} />}
      </div>

      {drill && (
        <DrilldownDrawer filters={filters} point={drill.point} title={drill.title}
                         onChange={(point) => setDrill({ ...drill, point })} onClose={closeDrill} />
      )}
    </div>
  );
}
