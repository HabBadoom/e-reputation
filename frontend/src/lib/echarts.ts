// The only place ECharts is imported: tree-shaken registration (only the charts and
// components used) and the AynPulse theme. Loaded on demand by components/analytics/EChart.
import {
  BarChart, GaugeChart, GraphChart, HeatmapChart, LineChart, PieChart, SankeyChart, ScatterChart, TreemapChart,
} from "echarts/charts";
import {
  AriaComponent, GraphicComponent, GridComponent, LegendComponent, MarkLineComponent, TooltipComponent,
  VisualMapComponent,
} from "echarts/components";
import * as echarts from "echarts/core";
import { CanvasRenderer } from "echarts/renderers";

echarts.use([
  BarChart, GaugeChart, GraphChart, HeatmapChart, LineChart, PieChart, SankeyChart, ScatterChart, TreemapChart,
  AriaComponent, GraphicComponent, GridComponent, LegendComponent, MarkLineComponent, TooltipComponent,
  VisualMapComponent, CanvasRenderer,
]);

export const THEME = "aynpulse";

// Palette of the interface (tailwind.config.ts) — sentiment colours are semantic.
export const COLORS = {
  ink: "#0f1f1c", soft: "#3d4f4b", mute: "#6b7d79", line: "#dcdad2", paper: "#ffffff",
  brand: "#0d6b5c", positive: "#1f7a4d", negative: "#b4372f", neutral: "#8a9a96",
  mixed: "#a86a10", uncertain: "#c9c6bc", unanalysed: "#e4e2da", info: "#2d5d8a",
};
// Categorical colours (brands, channels): distinguishable, readable on white.
export const CATEGORICAL = ["#0d6b5c", "#2d5d8a", "#a86a10", "#7a4fa0", "#c0567a", "#3f8f8a", "#5b6b2f", "#8a5a44"];

echarts.registerTheme(THEME, {
  color: CATEGORICAL,
  backgroundColor: "transparent",
  textStyle: { color: COLORS.soft, fontSize: 12 },
  categoryAxis: {
    axisLine: { lineStyle: { color: COLORS.line } }, axisTick: { show: false },
    axisLabel: { color: COLORS.mute }, splitLine: { show: false },
  },
  valueAxis: {
    axisLine: { show: false }, axisLabel: { color: COLORS.mute },
    splitLine: { lineStyle: { color: "#eeede8" } },
  },
  tooltip: {
    backgroundColor: "#0f1f1c", borderWidth: 0, textStyle: { color: "#ffffff", fontSize: 12 },
    extraCssText: "border-radius:6px;box-shadow:0 4px 14px rgba(0,0,0,.18);",
  },
  legend: { textStyle: { color: COLORS.soft } },
});

export { echarts };
