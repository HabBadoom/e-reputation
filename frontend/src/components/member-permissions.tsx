"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useI18n } from "@/components/providers";
import { Badge, Button, ErrorBanner, Spinner } from "@/components/ui";
import { api, type MemberPermissions } from "@/lib/api";
import type { MessageKey } from "@/lib/i18n";

const NEEDS: Record<string, string> = { "billing:manage": "billing:read" };

/** What this member may do beyond (or without) the role. The API checks every change. */
export function MemberPermissionsPanel({ membershipId }: { membershipId: string }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const key = ["member-permissions", membershipId];
  const url = `/members/${membershipId}/permissions`;
  const q = useQuery({ queryKey: key, queryFn: () => api.get<MemberPermissions>(url) });
  const [draft, setDraft] = useState<Record<string, boolean>>({});
  const save = useMutation({
    mutationFn: () => api.put<MemberPermissions>(url, { permissions: draft }),
    onSuccess: (d) => { qc.setQueryData(key, d); setDraft({}); },
  });
  if (q.error) return <ErrorBanner error={q.error} />;
  if (!q.data) return <Spinner />;
  const items = q.data.items;
  const on = (k: string) => draft[k] ?? items.find((i) => i.key === k)?.granted ?? false;
  const toggle = (k: string) => {
    const next = { ...draft, [k]: !on(k) };
    if (next[k] && NEEDS[k]) next[NEEDS[k]] = true;                    // managing needs to see
    if (!next[k]) for (const [child, parent] of Object.entries(NEEDS)) if (parent === k && on(child)) next[child] = false;
    setDraft(next);
  };
  const changed = items.some((i) => on(i.key) !== i.granted);
  return (
    <div className="w-full space-y-3 rounded bg-paper-sunk p-4 text-sm">
      <p className="text-xs text-ink-soft">{t("perm.help")}</p>
      <ul className="grid gap-2 sm:grid-cols-2">
        {items.map((i) => (
          <li key={i.key}>
            <label className={`flex items-start gap-2 ${i.editable ? "cursor-pointer" : "text-ink-mute"}`}>
              <input type="checkbox" className="mt-0.5" checked={on(i.key)} disabled={!i.editable || save.isPending} onChange={() => toggle(i.key)} />
              <span>{t(`perm.${i.key}` as MessageKey)} {on(i.key) !== i.from_role && <Badge tone="warn">{t("perm.custom")}</Badge>}</span>
            </label>
          </li>
        ))}
      </ul>
      <ErrorBanner error={save.error} />
      <div className="flex items-center gap-3">
        <Button disabled={!changed || save.isPending} onClick={() => save.mutate()}>{t("common.save")}</Button>
        {save.isSuccess && !changed && <span className="text-signal-pos">{t("common.saved")}</span>}
      </div>
    </div>
  );
}
