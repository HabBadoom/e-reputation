import { describe, expect, it } from "vitest";
import { TRIM, trimmed } from "./trim";

describe("one-page report too long for the page", () => {
  const ai = { verdict: "v", summary: ["a", "b", "c"], insights: [1, 2, 3, 4, 5], weak_signals: [1, 2],
               opportunities: [1, 2], risks: [1, 2], recommendations: [1, 2, 3, 4, 5], objections: [1] };
  it("never empties the risks or the opportunities", () => {
    const out = trimmed(ai, TRIM.length);
    expect(out.risks).toEqual([1]);
    expect(out.opportunities).toEqual([1]);
    expect(out.insights.length).toBeGreaterThanOrEqual(2);
    expect(out.recommendations).toHaveLength(3);
    expect(out.weak_signals).toEqual([]);
  });
  it("leaves the original and empty lists alone", () => {
    expect(trimmed({ ...ai, risks: [] }, TRIM.length).risks).toEqual([]);
    expect(trimmed(ai, 0)).toEqual(ai);
    expect(ai.risks).toHaveLength(2);
  });
});
