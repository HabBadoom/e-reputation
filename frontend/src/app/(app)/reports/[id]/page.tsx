"use client";

// A one-page insight report in the app: the same page as the PDF, every figure opening the
// mentions behind it (same days and filters as the report), and the PDF to download.
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { use, useMemo, useState } from "react";
import { DrilldownDrawer } from "@/components/analytics/DrilldownDrawer";
import { useI18n } from "@/components/providers";
import { OnePage, type OnePageData } from "@/components/reports/OnePage";
import { ErrorBanner, Spinner } from "@/components/ui";
import type { Drilldown } from "@/lib/analytics/drilldown";
import { parseFilters } from "@/lib/analytics/filters";
import { api, type Report } from "@/lib/api";

export default function OnePageReport({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { t } = useI18n();
  const report = useQuery({ queryKey: ["reports", id], queryFn: () => api.get<Report>(`/reports/${id}`) });
  const file = report.data?.status === "ready";       // ready but without a page: another kind of report
  const data = useQuery({
    queryKey: ["one-page", id], queryFn: () => api.get<OnePageData>(`/reports/${id}/one-page`),
    enabled: report.data?.kind === "analytics",      // the other kinds are files only
    retry: false,
    refetchInterval: (q) => (q.state.error && !file ? 5000 : false),     // not ready yet: try again
  });
  const filters = useMemo(() => data.data ? parseFilters(new URLSearchParams(data.data.query)) : null, [data.data]);
  const [drill, setDrill] = useState<{ d: Drilldown; title: string } | null>(null);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link href="/reports" className="text-sm text-brand hover:underline">← {t("op.back")}</Link>
        {report.data?.status === "ready" && (
          <a href={`/api/v1/reports/${id}/download`} className="rounded-full bg-volt px-4 py-1.5 text-sm font-semibold text-volt-ink hover:bg-volt-strong">
            {t("op.download")}
          </a>
        )}
      </div>
      {data.isLoading && <Spinner />}
      {(data.error || (report.data && report.data.kind !== "analytics")) && !data.data && <p className="text-sm text-ink-mute">{t(file ? "op.openFile" : "op.notReady")}</p>}
      <ErrorBanner error={report.error} />
      {data.data && <OnePage data={data.data} onDrill={(d, title) => setDrill({ d, title })} />}
      {drill && filters && (
        <DrilldownDrawer filters={filters} point={drill.d} title={drill.title}
                         onChange={(d) => setDrill({ ...drill, d })} onClose={() => setDrill(null)} />
      )}
    </div>
  );
}
