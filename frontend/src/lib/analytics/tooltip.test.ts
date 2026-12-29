import { describe, expect, it } from "vitest";
import { safeHtml, safeTooltips } from "./tooltip";

describe("chart tooltips", () => {
  const evil = '<img src=x onerror="alert(1)">';
  it("never render a name read on the internet as HTML", () => {
    expect(safeHtml(`${evil}<br/><b>Volume</b> : 3`))
      .toBe("&lt;img src=x onerror=&quot;alert(1)&quot;&gt;<br/><b>Volume</b> : 3");
  });
  it("escape at every level and leave the rest of the option alone", () => {
    const label = () => evil;
    const o = safeTooltips({
      tooltip: { trigger: "item", formatter: () => evil },
      series: [{ type: "sankey", data: [1, 2], label: { formatter: label }, tooltip: { formatter: () => evil } }],
    });
    expect(o.tooltip.formatter()).not.toContain("<img");
    expect(o.series[0].tooltip.formatter()).not.toContain("<img");
    expect(o.series[0].label.formatter).toBe(label);       // drawn on the canvas, not HTML
    expect(o.tooltip.trigger).toBe("item");
    expect(o.series[0].data).toEqual([1, 2]);
  });
});
