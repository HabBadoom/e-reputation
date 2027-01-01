import { describe, expect, it } from "vitest";
import { hasMessage } from "@/lib/i18n";

// Every signal the API can send has a sentence and, for the page without AI, a recommendation.
const KINDS = ["volume_up", "volume_down", "nss_up", "nss_down", "nss_level", "topic_rising", "topic_main",
  "topic_negative", "topic_positive", "threats", "complaints", "complaints_level", "purchase", "purchase_level",
  "recommendations", "recommendations_level", "channel_negative", "sov_up", "sov_down", "sov_level",
  "competitor_rising", "competitor_better", "viral"];

describe("one-page report without AI", () => {
  it.each(KINDS)("%s", (k) => {
    expect(hasMessage(`an.insight.${k}`)).toBe(true);
    expect(hasMessage(`op.rule.${k.replace(/_level$/, "")}`)).toBe(true);
  });
});
