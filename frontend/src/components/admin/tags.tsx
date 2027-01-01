"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useI18n } from "@/components/providers";
import { ErrorBanner } from "@/components/ui";
import type { Tag } from "@/lib/analytics/types";
import { api } from "@/lib/api";

const TAG_CLASS: Record<string, string> = {
  slate: "bg-slate-100 text-slate-700", green: "bg-emerald-100 text-emerald-800", red: "bg-red-100 text-red-800",
  amber: "bg-amber-100 text-amber-800", blue: "bg-sky-100 text-sky-800", violet: "bg-violet-100 text-violet-800",
  pink: "bg-pink-100 text-pink-800", teal: "bg-teal-100 text-teal-800",
};

/** Tags of one client; `base` is its address in the console. */
export function useClientTags(base: string) {
  return useQuery({ queryKey: ["admin", "tags", base], queryFn: () => api.get<Tag[]>(`${base}/tags`), staleTime: 60_000 });
}

/** The mention's tags: remove one, add an existing one or create a new one. */
export function TagEditor({ base, mentionId, current, onChange }: {
  base: string; mentionId: string; current: { id: string; name: string; color: string }[]; onChange: () => void;
}) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const tags = useClientTags(base);
  const [adding, setAdding] = useState(false);
  const [name, setName] = useState("");
  const done = () => { onChange(); void qc.invalidateQueries({ queryKey: ["admin", "tags"] }); };
  const link = useMutation({ mutationFn: (id: string) => api.put(`${base}/mentions/${mentionId}/tags/${id}`, {}), onSuccess: done });
  const unlink = useMutation({ mutationFn: (id: string) => api.del(`${base}/mentions/${mentionId}/tags/${id}`), onSuccess: done });
  const create = useMutation({
    mutationFn: async (n: string) => {
      const tag = await api.post<Tag>(`${base}/tags`, { name: n, color: "blue" });
      await api.put(`${base}/mentions/${mentionId}/tags/${tag.id}`, {});
    },
    onSuccess: () => { setName(""); setAdding(false); done(); },
  });
  const free = (tags.data ?? []).filter((x) => !current.some((c) => c.id === x.id));
  return (
    <div className="mt-2 flex flex-wrap items-center gap-1.5">
      {current.map((c) => (
        <span key={c.id} className={`flex items-center gap-1 rounded-full px-2 py-0.5 text-xs ${TAG_CLASS[c.color] ?? TAG_CLASS.slate}`}>
          {c.name}
          <button type="button" aria-label={t("an.untag", { tag: c.name })} onClick={() => unlink.mutate(c.id)}>×</button>
        </span>
      ))}
      {!adding ? (
        <button type="button" className="text-xs text-ink-mute hover:underline" onClick={() => setAdding(true)}>{t("an.addTag")}</button>
      ) : (
        <form className="flex items-center gap-1" onSubmit={(e) => { e.preventDefault(); if (name.trim()) create.mutate(name.trim()); }}>
          {free.length > 0 && (
            <select className="field w-auto py-0.5 text-xs" defaultValue="" aria-label={t("an.addTag")}
                    onChange={(e) => { if (e.target.value) { link.mutate(e.target.value); setAdding(false); } }}>
              <option value="">{t("an.pickTag")}</option>
              {free.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
            </select>
          )}
          <input className="field w-32 py-0.5 text-xs" maxLength={40} placeholder={t("an.newTag")} value={name}
                 onChange={(e) => setName(e.target.value)} aria-label={t("an.newTag")} />
          <button type="submit" className="text-xs text-brand hover:underline" disabled={!name.trim() || create.isPending}>{t("common.save")}</button>
          <button type="button" className="text-xs text-ink-mute" onClick={() => setAdding(false)}>{t("common.cancel")}</button>
        </form>
      )}
      <ErrorBanner error={link.error ?? unlink.error ?? create.error} />
    </div>
  );
}
