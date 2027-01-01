import { describe, expect, it } from "vitest";
import { DEFAULTS, nextDay, parseFilters, resetFilters, toApiQuery, toSearch, type PageFilters } from "./filters";

const sp = (q: string) => new URLSearchParams(q);

describe("page filters in the URL", () => {
  it("defaults when the URL is empty", () => {
    expect(parseFilters(sp(""))).toEqual(DEFAULTS);
    expect(toSearch(DEFAULTS)).toBe("");
  });

  it("round-trips every filter", () => {
    const f: PageFilters = {
      tab: "sentiment", period: "custom", start: "2026-11-01", end: "2026-11-30", compare: false,
      brand: "b1", sectors: ["5d6e7f80-1a2b-4c3d-8e9f-0a1b2c3d4e5f", "6e7f8091-2b3c-4d5e-9f0a-1b2c3d4e5f60"],
      channels: ["facebook", "web"], sentiments: ["negative"], languages: ["ar-DZ"],
      contents: ["comment"], zones: ["dz", "unknown"], tags: ["0b0c5f2e-6a41-4c7e-9a1b-2f3c4d5e6f70"],
    };
    expect(parseFilters(sp(toSearch(f)))).toEqual(f);
  });

  it("drops unknown values and invalid custom periods", () => {
    const f = parseFilters(sp("tab=x&period=1y&channel=nope&channel=facebook&channel=facebook&sentiment=bad"));
    expect(f.tab).toBe("executive");
    expect(f.period).toBe("30d");
    expect(f.channels).toEqual(["facebook"]);
    expect(f.sentiments).toEqual([]);
    expect(parseFilters(sp("tag=not-a-uuid")).tags).toEqual([]);
    expect(parseFilters(sp("zone=dz&zone=mars")).zones).toEqual(["dz"]);
    // A sector only goes with its brand.
    expect(parseFilters(sp("sector=5d6e7f80-1a2b-4c3d-8e9f-0a1b2c3d4e5f")).sectors).toEqual([]);
    expect(parseFilters(sp("period=custom&start=2026-12-05&end=2026-12-01")).period).toBe("30d");
    expect(parseFilters(sp("period=custom&start=2026-12-01")).period).toBe("30d");
  });

  it("builds the API query (custom end is inclusive)", () => {
    const q = toApiQuery({ ...DEFAULTS, period: "custom", start: "2026-12-01", end: "2026-12-31",
      brand: "b1", channels: ["tiktok", "rss"] });
    expect(q.get("start")).toBe("2026-12-01T00:00:00");
    expect(q.get("end")).toBe("2027-01-01T00:00:00");
    expect(q.get("brand_id")).toBe("b1");
    expect(q.getAll("channel")).toEqual(["tiktok", "rss"]);
    expect(q.has("period")).toBe(false);
    expect(toApiQuery(DEFAULTS).get("period")).toBe("30d");
  });

  it("next day crosses months and leap years", () => {
    expect(nextDay("2028-02-28")).toBe("2028-02-29");
    expect(nextDay("2026-02-28")).toBe("2026-03-01");
  });

  it("zone: Algeria by default, every zone on request", () => {
    expect(parseFilters(sp("")).zones).toEqual(["dz"]);
    expect(toApiQuery(DEFAULTS).getAll("zone")).toEqual(["dz"]);
    const all = { ...DEFAULTS, zones: [] };
    expect(toSearch(all)).toBe("zone=all");
    expect(parseFilters(sp(toSearch(all))).zones).toEqual([]);
    expect(toApiQuery(all).has("zone")).toBe(false);
    expect(parseFilters(sp("zone=foreign")).zones).toEqual(["foreign"]);
  });

  it("reset keeps the tab", () => {
    expect(resetFilters({ ...DEFAULTS, tab: "crisis", channels: ["web"] })).toEqual({ ...DEFAULTS, tab: "crisis" });
  });
});
