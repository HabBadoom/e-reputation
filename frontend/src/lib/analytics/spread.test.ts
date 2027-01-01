import { describe, expect, it } from "vitest";
import { lines, media, stepOf, steps, type Cascade } from "./spread";
import type { Spread } from "./types";

const at = (hours: number, comments = 0): Spread => ({ source: "s", label: `site ${hours}`, channel: "web", published_at: null,
  url: "", same_text: true, via: "", hours, comments, reactions: 0, shares: 0 });
const story = (origin: Spread, reposts: Spread[]): Cascade => ({ id: "1", title: "t", url: "", origin, reposts, hours_to_last: 0, public: 0 });

describe("chain of a story", () => {
  it("places each relay in its time step", () => {
    expect([0, 6, 6.1, 24, 72, 73].map(stepOf)).toEqual(["h6", "h6", "h24", "h24", "d3", "later"]);
  });
  it("keeps every relay, in order, without empty steps", () => {
    const s = steps(story(at(0), [at(1), at(5), at(50)]));
    expect(s.map((x) => [x.key, x.relays.length])).toEqual([["h6", 2], ["d3", 1]]);
  });
  it("counts the lines to draw", () => {
    expect(lines(story(at(0, 4), [at(1)]), 1)).toBe(2);
    expect(lines(story(at(0, 4), []), 0)).toBe(1);
    expect(lines(story(at(0), [at(1), at(50)]), 2)).toBe(3);
  });
  it("groups the relays by medium, the first reached first", () => {
    const on = (channel: string, hours: number) => ({ ...at(hours), channel });
    const m = media(story(at(0), [on("facebook", 1), on("rss", 2), on("web", 3), on("facebook", 9)]));
    expect(m.map((x) => [x.key, x.relays.length])).toEqual([["facebook", 2], ["web", 2]]);
  });
});
