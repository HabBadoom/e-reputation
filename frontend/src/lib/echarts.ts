// The only place ECharts is imported: tree-shaken registration (only the charts and
// components used) and the AynPulse theme. Loaded on demand by components/analytics/EChart.
import {
  BarChart, GaugeChart, GraphChart, HeatmapChart, LineChart, PieChart, SankeyChart, ScatterChart, TreeChart, TreemapChart,
} from "echarts/charts";
import {
  AriaComponent, GraphicComponent, GridComponent, LegendComponent, MarkLineComponent, TooltipComponent,
  VisualMapComponent,
} from "echarts/components";
import * as echarts from "echarts/core";
import { CanvasRenderer } from "echarts/renderers";

echarts.use([
  BarChart, GaugeChart, GraphChart, HeatmapChart, LineChart, PieChart, SankeyChart, ScatterChart, TreeChart, TreemapChart,
  AriaComponent, GraphicComponent, GridComponent, LegendComponent, MarkLineComponent, TooltipComponent,
  VisualMapComponent, CanvasRenderer,
]);

export const THEME = "aynpulse";
export const THEME_DARK = "aynpulse-dark";

const dark = () => typeof document !== "undefined" && document.documentElement.classList.contains("dark");
const LIGHT_UI = { ink: "#0b1220", soft: "#3b4658", mute: "#596475", line: "#dde3ea", paper: "#ffffff", grid: "#eef1f5", track: "#eaeef3" };
const DARK_UI = { ink: "#e6edf5", soft: "#a9b4c4", mute: "#8c98aa", line: "#212c40", paper: "#0f1624", grid: "#1a2436", track: "#1b2537" };

// Palette of the interface (globals.css). Sentiment colours are semantic and read on both
// themes; ink, soft, mute, line, paper, grid and track follow the theme when an option is built.
export const COLORS = {
  get ink() { return (dark() ? DARK_UI : LIGHT_UI).ink; },
  get soft() { return (dark() ? DARK_UI : LIGHT_UI).soft; },
  get mute() { return (dark() ? DARK_UI : LIGHT_UI).mute; },
  get line() { return (dark() ? DARK_UI : LIGHT_UI).line; },
  get paper() { return (dark() ? DARK_UI : LIGHT_UI).paper; },
  get grid() { return (dark() ? DARK_UI : LIGHT_UI).grid; },
  get track() { return (dark() ? DARK_UI : LIGHT_UI).track; },
  brand: "#16a34a", volt: "#b6ff3b", positive: "#16a34a", negative: "#e0413a", neutral: "#94a3b8",
  mixed: "#f59e0b", uncertain: "#cbd5e1", unanalysed: "#e2e8f0", info: "#3b82f6",
};
// Categorical colours (brands, channels): vivid, distinguishable on white and on dark.
export const CATEGORICAL = ["#16a34a", "#3b82f6", "#f59e0b", "#a855f7", "#ec4899", "#14b8a6", "#84cc16", "#f97316"];

function theme(ui: typeof LIGHT_UI) {
  return {
    color: CATEGORICAL,
    backgroundColor: "transparent",
    textStyle: { color: ui.soft, fontSize: 12 },
    categoryAxis: {
      axisLine: { lineStyle: { color: ui.line } }, axisTick: { show: false },
      axisLabel: { color: ui.mute }, splitLine: { show: false },
    },
    valueAxis: {
      axisLine: { show: false }, axisLabel: { color: ui.mute },
      splitLine: { lineStyle: { color: ui.grid } },
    },
    tooltip: {
      backgroundColor: ui === DARK_UI ? "#1b2537" : "#0b1220", borderWidth: ui === DARK_UI ? 1 : 0,
      borderColor: "#2b3850", textStyle: { color: "#ffffff", fontSize: 12 },
      extraCssText: "border-radius:8px;box-shadow:0 6px 18px rgba(0,0,0,.25);",
    },
    legend: { textStyle: { color: ui.soft } },
  };
}
echarts.registerTheme(THEME, theme(LIGHT_UI));
echarts.registerTheme(THEME_DARK, theme(DARK_UI));

export { echarts };
