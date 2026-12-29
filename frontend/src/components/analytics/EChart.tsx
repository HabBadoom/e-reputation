"use client";

// ECharts in React: loaded on demand (never on the server), resized with its container,
// accessible (aria description + role=img), reduced motion respected, PNG export.
import type { EChartsCoreOption, EChartsType } from "echarts/core";
import { useEffect, useImperativeHandle, useRef, type Ref } from "react";
import { safeTooltips } from "@/lib/analytics/tooltip";
import { useThemeMode } from "@/lib/theme";

export interface ChartClick {
  componentType: string;
  seriesIndex?: number;
  seriesName?: string;
  dataIndex: number;
  name: string;
  dataType?: "node" | "edge";
  data?: unknown;
}

export interface EChartHandle {
  toPng: () => string | null;
}

export function EChart({ option, height = 280, label, onClick, ref }: {
  option: EChartsCoreOption;
  height?: number;
  label: string;
  onClick?: (p: ChartClick) => void;
  ref?: Ref<EChartHandle>;
}) {
  const el = useRef<HTMLDivElement>(null);
  const chart = useRef<EChartsType | null>(null);
  const click = useRef(onClick);
  click.current = onClick;
  const latest = useRef(option);
  latest.current = option;
  const font = useRef("sans-serif");
  const mode = useThemeMode();          // the chart is drawn again in the other theme

  useImperativeHandle(ref, () => ({
    toPng: () => chart.current?.getDataURL({ type: "png", pixelRatio: 2,
                                             backgroundColor: mode === "dark" ? "#0f1624" : "#ffffff" }) ?? null,
  }), [mode]);

  useEffect(() => {
    let disposed = false;
    let observer: ResizeObserver | null = null;
    void import("@/lib/echarts").then(({ echarts, THEME, THEME_DARK }) => {
      if (disposed || !el.current) return;
      // Canvas text must use the page's real font (next/font names are generated), or
      // ECharts measures one font and draws another: legends then overlap.
      font.current = getComputedStyle(el.current).fontFamily || "sans-serif";
      const c = echarts.init(el.current, mode === "dark" ? THEME_DARK : THEME, { renderer: "canvas" });
      chart.current = c;
      c.setOption(withDefaults(latest.current, font.current), { notMerge: true });
      c.on("click", (p: unknown) => click.current?.(p as ChartClick));
      // web fonts may finish loading after the first draw: lay the text out again
      void document.fonts?.ready.then(() => {
        if (!disposed) c.setOption(withDefaults(latest.current, font.current), { notMerge: true });
      });
      observer = new ResizeObserver(() => c.resize());
      observer.observe(el.current);
    });
    return () => {
      disposed = true;
      observer?.disconnect();
      chart.current?.dispose();
      chart.current = null;
    };
  }, [mode]);

  useEffect(() => {
    chart.current?.setOption(withDefaults(option, font.current), { notMerge: true, lazyUpdate: true });
  }, [option]);

  return (
    <div ref={el} role="img" aria-label={label} style={{ height, width: "100%" }}
         className={onClick ? "cursor-pointer" : undefined} />
  );
}

function withDefaults(option: EChartsCoreOption, fontFamily: string): EChartsCoreOption {
  const reduced = typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  return { aria: { enabled: true }, animation: !reduced, textStyle: { fontFamily }, ...safeTooltips(option) };
}
