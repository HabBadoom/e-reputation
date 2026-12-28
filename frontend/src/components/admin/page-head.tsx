"use client";

import { useI18n } from "@/components/providers";
import type { MessageKey } from "@/lib/i18n";
import { useMe } from "@/lib/session";

export function PageHead({ title, help }: { title: MessageKey; help?: MessageKey }) {
  const { t } = useI18n();
  return (
    <div>
      <h1 className="text-2xl font-semibold">{t(title)}</h1>
      {help && <p className="mt-1 max-w-3xl text-sm text-ink-soft">{t(help)}</p>}
    </div>
  );
}

/** Some data is still read one organisation at a time (row-level security): say which one. */
export function ScopeNote() {
  const { t } = useI18n();
  const name = useMe().data?.tenant.name;
  return name ? <p role="note" className="rounded border border-signal-info/30 bg-signal-info/10 px-3 py-2 text-sm">{t("adm.scope", { org: name })}</p> : null;
}
