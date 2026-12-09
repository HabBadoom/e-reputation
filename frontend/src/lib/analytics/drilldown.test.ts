import { describe, expect, it } from "vitest";
import { drillQuery, growthDrill, isEmpty, sentimentDrill, timelineDrill, withoutKey } from "./drilldown";

describe("drill-down contract", () => {
  it("timeline buckets open their local day (and hour)", () => {
    const b = { t: "2026-12-08T14:00:00+01:00", volume: 3, engagement: 0 };
    expect(timelineDrill(b, "day")).toEqual({ day: "2026-12-08" });
    expect(timelineDrill(b, "hour")).toEqual({ day: "2026-12-08", hour: 14 });
  });

  it("donut and waterfall", () => {
    expect(sentimentDrill("negative")).toEqual({ sentiment: "negative" });
    expect(growthDrill({ key: "tiktok", base: 3, value: 2, delta: -2 })).toEqual({ channel: "tiktok" });
    expect(growthDrill({ key: "previous", base: 0, value: 9, delta: 0 })).toBeNull();
    expect(growthDrill({ key: "current", base: 0, value: 9, delta: 0 })).toBeNull();
  });

  it("serialises as d_* parameters and removes chips", () => {
    const d = { channel: "facebook", day: "2026-12-08", hour: 0 };
    expect(drillQuery(d).toString()).toBe("d_channel=facebook&d_day=2026-12-08&d_hour=0");
    expect(withoutKey(d, "hour")).toEqual({ channel: "facebook", day: "2026-12-08" });
    expect(isEmpty({})).toBe(true);
    expect(isEmpty(withoutKey({ channel: "web" }, "channel"))).toBe(true);
  });
});
