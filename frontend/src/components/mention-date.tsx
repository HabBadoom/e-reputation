"use client";

import { useI18n } from "@/components/providers";
import type { Mention } from "@/lib/api";

/** Publication date; when the site or network does not give it, the day AynPulse found the
 *  mention, and it says so: the two are never confused. */
export function MentionDate({ m }: { m: Pick<Mention, "published_at" | "published_at_source" | "collected_at"> }) {
  const { t, fmtDate } = useI18n();
  if (!m.published_at) return <span>{t("mentions.foundOn", { d: fmtDate(m.collected_at) })}</span>;
  const approx = m.published_at_source === "provider_relative";
  return (
    <span title={approx ? t("mentions.dateApprox") : undefined}>
      {approx && "≈ "}{fmtDate(m.published_at)}
    </span>
  );
}
