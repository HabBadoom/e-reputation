// Chain of a story as a tree: first publication → time steps → relays → public response.
import type { Propagation, Spread } from "./types";

export type Cascade = Propagation["cascades"][number];
export type StepKey = "h6" | "h24" | "d3" | "later";

/** Time step of a relay, in hours after the first publication. */
export const stepOf = (hours: number): StepKey => (hours <= 6 ? "h6" : hours <= 24 ? "h24" : hours <= 72 ? "d3" : "later");

/** Relays grouped by time step, in order; empty steps are left out. */
export function steps(c: Cascade): { key: StepKey; relays: Spread[] }[] {
  return (["h6", "h24", "d3", "later"] as const)
    .map((key) => ({ key, relays: c.reposts.filter((r) => stepOf(r.hours) === key) }))
    .filter((s) => s.relays.length > 0);
}

/** Web pages and news feeds are one medium. */
export const mediumOf = (channel: string) => (channel === "rss" ? "web" : channel);

/** Relays grouped by medium (Facebook, web…), the first medium reached first. */
export function media(c: Cascade): { key: string; relays: Spread[] }[] {
  const groups = new Map<string, Spread[]>();
  for (const r of c.reposts) groups.set(mediumOf(r.channel), [...(groups.get(mediumOf(r.channel)) ?? []), r]);
  return [...groups].map(([key, relays]) => ({ key, relays }));
}

export const hasPublic = (s: Spread) => s.comments + s.reactions + s.shares > 0;

/** Lines of the drawing: one per leaf, and the gap left between two groups of relays. */
export const lines = (c: Cascade, groups: number) =>
  c.reposts.length + (hasPublic(c.origin) ? 1 : 0) + Math.max(0, groups - 1);
