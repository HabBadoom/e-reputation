import { describe, expect, it } from "vitest";
import { layoutCloud, toneOf, type CloudItem } from "./cloud";

const item = (key: string, count: number, positive = 0, neutral = 0, negative = 0): CloudItem =>
  ({ key, label: key, count, positive, neutral, negative });

describe("word cloud", () => {
  const items = Array.from({ length: 80 }, (_, i) => item(`mot${i}`, Math.round(300 / (i + 1)) + 1, i % 3, 1, i % 5));
  const placed = layoutCloud(items, 640, 340, (t, s) => t.length * s * 0.56);

  it("places words without overlap, inside the box, the most used largest and central", () => {
    expect(placed.length).toBeGreaterThan(60);
    for (const [i, a] of placed.entries()) {
      expect(a.x).toBeGreaterThanOrEqual(0);
      expect(a.y).toBeGreaterThanOrEqual(0);
      expect(a.x + a.w).toBeLessThanOrEqual(640);
      expect(a.y + a.h).toBeLessThanOrEqual(340);
      for (const b of placed.slice(i + 1)) {
        const apart = a.x >= b.x + b.w || b.x >= a.x + a.w || a.y >= b.y + b.h || b.y >= a.y + a.h;
        expect(apart).toBe(true);
      }
    }
    const first = placed[0];
    expect(first.item.key).toBe("mot0");
    expect(first.size).toBe(Math.max(...placed.map((p) => p.size)));
    expect(Math.abs(first.x + first.w / 2 - 320)).toBeLessThan(40);
    expect(Math.abs(first.y + first.h / 2 - 170)).toBeLessThan(40);
  });

  it("colours by the net tone of the mentions", () => {
    expect(toneOf(item("a", 10, 6, 2, 2))).toBe("positive");   // +40 points
    expect(toneOf(item("b", 10, 1, 2, 7))).toBe("negative");
    expect(toneOf(item("c", 10, 3, 4, 3))).toBe("neutral");
    expect(toneOf(item("d", 10))).toBe("neutral");              // nothing analysed
  });
});
