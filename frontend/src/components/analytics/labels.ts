"use client";

// Labels of filter values and drill-down keys, in the interface language.
import { useCallback } from "react";
import { langLabel } from "@/components/analysis";
import { useI18n } from "@/components/providers";
import { hasMessage, type MessageKey } from "@/lib/i18n";

export function useOptionLabel() {
  const { t } = useI18n();
  return useCallback((kind: string, value: string): string => {
    const key = ({
      channels: `coverage.channel.${value}`, channel: `coverage.channel.${value}`,
      sentiments: `an.s.${value}`, sentiment: `an.s.${value}`,
      contents: `an.c.${value}`, content: `an.c.${value}`,
      intent: `intent.${value}`, emotion: `an.e.${value}`,
      zones: `zone.${value}`, zone: `zone.${value}`,
    } as Record<string, string>)[kind];
    if (kind === "languages" || kind === "language") return langLabel(value, t);
    if (key && hasMessage(key)) return t(key as MessageKey);
    if ((kind === "channels" || kind === "channel") && value === "social") return t("an.socialOther");
    return value;
  }, [t]);
}
