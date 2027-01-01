import type { Locale } from "./i18n";

const intl = (l: Locale) => (l === "ar" ? "ar-DZ" : l === "fr" ? "fr-DZ" : "en-GB");

/** Amounts are stored in minor units (centimes). */
export function fmtMoney(minor: number, currency: string, locale: Locale): string {
  try {
    return new Intl.NumberFormat(intl(locale), { style: "currency", currency, minimumFractionDigits: 2 }).format(minor / 100);
  } catch {
    return `${(minor / 100).toFixed(2)} ${currency}`;
  }
}

export function fmtDay(iso: string | null, locale: Locale): string {
  if (!iso) return "—";
  return new Intl.DateTimeFormat(intl(locale), { dateStyle: "medium" }).format(new Date(iso));
}

/** "123,45" or "123.45" typed by an administrator → minor units; null if invalid. */
export function parseMoney(s: string): number | null {
  const v = Number(s.replace(/\s/g, "").replace(",", "."));
  return Number.isFinite(v) && v >= 0 ? Math.round(v * 100) : null;
}

/** What a client sees of the plan. The API sends nothing else. */
export const USAGE_ROWS = [
  "max_brands", "max_members", "max_monitoring_projects", "max_reports_per_month",
] as const;

/** Why a client stops; same list as the API. */
export const CANCEL_REASONS = [
  "too_expensive", "not_used", "missing_feature", "results", "other_solution", "activity_ends", "other",
] as const;

/** Status of an invoice as a client reads it (computed by the API). */
export type ClientInvoiceStatus = "paid" | "pending" | "overdue" | "cancelled";
export const clientInvoiceTone = (s: ClientInvoiceStatus) =>
  s === "paid" ? "brand" : s === "overdue" ? "neg" : s === "pending" ? "warn" : "neutral";

/** What remains to be paid, one total per currency; cancelled and paid invoices are left out. */
export function amountDue(invoices: { status: ClientInvoiceStatus; currency: string; total_minor: number }[]) {
  const due = new Map<string, number>();
  for (const i of invoices) {
    if (i.status === "pending" || i.status === "overdue") due.set(i.currency, (due.get(i.currency) ?? 0) + i.total_minor);
  }
  return [...due].map(([currency, minor]) => ({ currency, minor }));
}

export const invoiceTone = (s: "draft" | "issued" | "paid" | "void") =>
  s === "paid" ? "brand" : s === "issued" ? "warn" : "neutral";
