import { describe, expect, it } from "vitest";
import { fmtChange, fmtPercent, toCsv, trendOf } from "./format";

describe("formatting", () => {
  it("changes and trends", () => {
    expect(trendOf(null)).toBeNull();
    expect(trendOf(0.001)).toBe("flat");
    expect(trendOf(0.2)).toBe("up");
    expect(trendOf(-0.2)).toBe("down");
    expect(fmtChange(null, "en")).toBe("—");
    expect(fmtChange(0.25, "en")).toBe("+25%");
    expect(fmtPercent(0.5, "en")).toBe("50%");
  });

  it("CSV has a BOM, quotes and neutralised formulas", () => {
    const csv = toCsv([["a", "b;c"], ["=1+1", -5], ["سيفيتال", null]]);
    expect(csv.startsWith("﻿")).toBe(true);
    expect(csv).toBe("﻿a;\"b;c\"\r\n'=1+1;-5\r\nسيفيتال;");
  });
});
