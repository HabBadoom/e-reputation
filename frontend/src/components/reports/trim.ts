// Lists trimmed, one item at a time and in this order, while the printed page overflows.
type Key = "weak_signals" | "opportunities" | "risks" | "insights" | "recommendations" | "summary" | "objections";
export const TRIM: Key[] =
  ["weak_signals", "opportunities", "risks", "objections", "insights", "recommendations", "weak_signals", "insights",
   "opportunities", "risks", "objections", "summary", "insights", "recommendations"];
// Never emptied: a page without its risks would read as "nothing to report".
export const MIN_LEFT: Partial<Record<Key, number>> =
  { recommendations: 3, insights: 2, summary: 1, objections: 1, opportunities: 1, risks: 1 };

/** A copy of the AI's lists after `steps` cuts. */
export function trimmed<T extends object>(ai: T, steps: number): T {
  const lists = { ...ai } as Record<string, unknown>;
  for (const k of Object.keys(lists)) if (Array.isArray(lists[k])) lists[k] = [...(lists[k] as unknown[])];
  for (const k of TRIM.slice(0, steps)) {
    const list = lists[k];
    if (Array.isArray(list) && list.length > (MIN_LEFT[k] ?? 0)) list.pop();
  }
  return lists as T;
}
