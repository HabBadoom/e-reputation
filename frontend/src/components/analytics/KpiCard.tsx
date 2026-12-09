"use client";

// A key figure: value, change vs the previous period (arrow + signed text, never colour alone),
// a sparkline, or the reason the value is missing.
import { useMemo } from "react";
import { useI18n } from "@/components/providers";
import { fmtChange, trendOf } from "@/lib/analytics/format";
import type { Kpi } from "@/lib/analytics/types";
import { COLORS } from "@/lib/echarts";
import type { MessageKey } from "@/lib/i18n";
import { EChart } from "./EChart";

export function KpiCard({ label, info, kpi, display, compare, goodWhenUp = true }: {
  label: string;
  info: string;
  kpi: Kpi;
  display: (v: number) => string;
  compare: boolean;
  goodWhenUp?: boolean;
}) {
  const { t, locale } = useI18n();
  const trend = trendOf(kpi.change);
  const good = trend === "flat" || trend === null ? null : (trend === "up") === goodWhenUp;
  const spark = useMemo(() => kpi.series.length > 1 ? {
    grid: { left: 0, right: 0, top: 2, bottom: 2 },
    xAxis: { type: "category", show: false, data: kpi.series.map((_, i) => i) },
    yAxis: { type: "value", show: false },
    tooltip: { show: false },
    series: [{ type: "line", data: kpi.series, symbol: "none", smooth: true,
               lineStyle: { width: 1.5, color: COLORS.brand }, areaStyle: { color: "rgba(13,107,92,0.08)" } }],
  } : null, [kpi.series]);

  return (
    <div className="card flex flex-col p-4" title={info}>
      <p className="text-xs font-medium uppercase tracking-wide text-ink-mute">{label}</p>
      {kpi.available && kpi.value !== null ? (
        <>
          <p className="mt-1 text-2xl font-semibold tabular-nums">{display(kpi.value)}</p>
          {compare && (
            <p className={`mt-0.5 text-xs tabular-nums ${good === null ? "text-ink-mute" : good ? "text-signal-pos" : "text-signal-neg"}`}>
              {trend === null
                ? (kpi.previous === 0 ? t("an.new") : "—")
                : <><span aria-hidden>{trend === "up" ? "▲" : trend === "down" ? "▼" : "■"}</span>{" "}
                   {fmtChange(kpi.change, locale)} {t("an.vsPrevious")}</>}
            </p>
          )}
          {kpi.coverage !== null && kpi.coverage < 1 && (
            <p className="mt-0.5 text-xs text-ink-mute">{t("an.coverage", { n: Math.round(kpi.coverage * 100) })}</p>
          )}
        </>
      ) : (
        <p className="mt-2 text-sm text-ink-mute">{t(`an.reason.${kpi.reason ?? "sample_too_small"}` as MessageKey)}</p>
      )}
      {spark && kpi.available && <div className="mt-auto pt-2"><EChart option={spark} height={36} label={label} /></div>}
    </div>
  );
}
