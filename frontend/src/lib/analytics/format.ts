// Number and date formatting with Intl, in the interface language.
import type { Locale } from "@/lib/i18n";

export function intlLocale(locale: Locale): string {
  return locale === "ar" ? "ar-DZ" : locale === "fr" ? "fr-DZ" : "en-GB";
}

export function fmtNumber(n: number | null | undefined, locale: Locale, compact = false): string {
  if (n === null || n === undefined || Number.isNaN(n)) return "—";
  return new Intl.NumberFormat(intlLocale(locale), compact ? { notation: "compact", maximumFractionDigits: 1 } : { maximumFractionDigits: 1 }).format(n);
}

/** A ratio as a percentage (0.25 → 25 %). */
export function fmtPercent(ratio: number | null | undefined, locale: Locale, digits = 0): string {
  if (ratio === null || ratio === undefined || Number.isNaN(ratio)) return "—";
  return new Intl.NumberFormat(intlLocale(locale), { style: "percent", maximumFractionDigits: digits }).format(ratio);
}

export type Trend = "up" | "down" | "flat";

export function trendOf(change: number | null | undefined): Trend | null {
  if (change === null || change === undefined) return null;
  if (Math.abs(change) < 0.005) return "flat";
  return change > 0 ? "up" : "down";
}

/** Signed percentage for a change ratio: +12 %, −8 %. */
export function fmtChange(change: number | null | undefined, locale: Locale): string {
  if (change === null || change === undefined) return "—";
  return new Intl.NumberFormat(intlLocale(locale), { style: "percent", maximumFractionDigits: 0, signDisplay: "exceptZero" }).format(change);
}

/** Label of a timeline bucket in the analytics timezone. */
export function fmtBucket(iso: string, granularity: "hour" | "day", locale: Locale, timeZone: string): string {
  const opts: Intl.DateTimeFormatOptions = granularity === "hour"
    ? { hour: "2-digit", minute: "2-digit", hourCycle: "h23", timeZone }
    : { day: "numeric", month: "short", timeZone };
  return new Intl.DateTimeFormat(intlLocale(locale), opts).format(new Date(iso));
}

export function fmtDay(iso: string, locale: Locale, timeZone: string): string {
  return new Intl.DateTimeFormat(intlLocale(locale), { dateStyle: "medium", timeZone }).format(new Date(iso));
}

/** CSV with a BOM so Excel reads UTF-8 (Arabic) correctly; formulas neutralised. */
export function toCsv(rows: (string | number | null)[][], sep = ";"): string {
  const cell = (v: string | number | null) => {
    let s = v === null ? "" : String(v);
    if (typeof v === "string" && /^[=+\-@\t\r]/.test(s)) s = "'" + s;
    return /[";\n\r,]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  return "﻿" + rows.map((r) => r.map(cell).join(sep)).join("\r\n");
}
