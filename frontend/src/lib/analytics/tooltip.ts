// ECharts writes the text returned by a tooltip formatter as HTML. That text contains names
// read on the internet (authors, hashtags, topics): everything is escaped here, in one place,
// and only the line breaks and bold written by our own formatters are put back.
const ENTITY: Record<string, string> = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

export const safeHtml = (text: string): string => text
  .replace(/[&<>"']/g, (c) => ENTITY[c])
  .replace(/&lt;(br\/?|b|\/b)&gt;/g, "<$1>");

type Formatter = (...args: unknown[]) => unknown;

/** The same option with every tooltip formatter escaped, at any depth (series, axis, data). */
export function safeTooltips<T>(option: T): T {
  if (Array.isArray(option)) {
    return (option.some((x) => x !== null && typeof x === "object") ? option.map(safeTooltips) : option) as T;
  }
  if (option === null || typeof option !== "object" || Object.getPrototypeOf(option) !== Object.prototype) return option;
  const out: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(option)) {
    const f = k === "tooltip" ? (v as { formatter?: unknown } | null)?.formatter : undefined;
    out[k] = typeof f === "function"
      ? { ...(v as object), formatter: (...a: unknown[]) => { const r = (f as Formatter)(...a); return typeof r === "string" ? safeHtml(r) : r; } }
      : safeTooltips(v);
  }
  return out as T;
}
