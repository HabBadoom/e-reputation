"use client";

// Saved views (named filters shared in the organization, optionally e-mailed weekly or monthly
// to oneself), CSV export of the current tab, print / PDF in white label.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useI18n } from "@/components/providers";
import { ErrorBanner } from "@/components/ui";
import { toApiQuery, toSearch, type PageFilters } from "@/lib/analytics/filters";
import { api } from "@/lib/api";
import { useCan, useMe } from "@/lib/session";

interface View {
  id: string; name: string; query: string; schedule: "none" | "weekly" | "monthly";
  recipients: string[]; last_sent_at: string | null; created_by: string | null;
}

export function ShareBar({ filters, onApply }: { filters: PageFilters; onApply: (query: string) => void }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const me = useMe();
  const canWrite = useCan("nlp:correct");
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const box = useRef<HTMLDivElement>(null);
  const views = useQuery({ queryKey: ["analytics-views"], queryFn: () => api.get<View[]>("/analytics/views") });
  const refresh = () => void qc.invalidateQueries({ queryKey: ["analytics-views"] });
  const save = useMutation({
    mutationFn: () => api.post<View>("/analytics/views", { name, query: toSearch(filters) }),
    onSuccess: () => { setName(""); refresh(); },
  });
  const update = useMutation({
    mutationFn: (v: View) => api.put<View>(`/analytics/views/${v.id}`, {
      name: v.name, query: v.query, schedule: v.schedule, recipients: v.recipients }),
    onSuccess: refresh,
  });
  const remove = useMutation({ mutationFn: (id: string) => api.del(`/analytics/views/${id}`), onSuccess: refresh });

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => { if (box.current && !box.current.contains(e.target as Node)) setOpen(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", close); document.removeEventListener("keydown", esc); };
  }, [open]);

  const csv = `/api/v1/analytics/export.csv?${new URLSearchParams([["tab", filters.tab], ...toApiQuery(filters)])}`;
  const print = `/print/analytics?${toSearch(filters)}`;
  const uid = me.data?.user_id ?? "";
  const setSchedule = (v: View, schedule: View["schedule"]) =>
    update.mutate({ ...v, schedule, recipients: schedule === "none" ? v.recipients.filter((r) => r !== uid)
      : Array.from(new Set([...v.recipients, uid])) });

  return (
    <div className="flex flex-wrap items-center gap-2">
      <div className="relative" ref={box}>
        <button type="button" aria-haspopup="true" aria-expanded={open} onClick={() => setOpen(!open)}
                className="rounded border border-line bg-paper-raised px-3 py-1.5 text-sm text-ink-soft hover:bg-paper-sunk">
          {t("an.views")} ({views.data?.length ?? 0}) <span aria-hidden>▾</span>
        </button>
        {open && (
          <div className="absolute end-0 z-40 mt-1 w-80 rounded border border-line bg-paper-raised p-3 text-sm shadow-lg">
            {views.data?.length ? (
              <ul className="mb-3 max-h-72 divide-y divide-line overflow-y-auto">
                {views.data.map((v) => (
                  <li key={v.id} className="py-2">
                    <div className="flex items-center justify-between gap-2">
                      <button type="button" className="text-start font-medium hover:underline"
                              onClick={() => { onApply(v.query); setOpen(false); }}>{v.name}</button>
                      {canWrite && (
                        <button type="button" className="text-xs text-ink-mute hover:text-signal-neg"
                                aria-label={t("an.deleteView", { name: v.name })} onClick={() => remove.mutate(v.id)}>×</button>
                      )}
                    </div>
                    {canWrite && (
                      <label className="mt-1 flex items-center gap-2 text-xs text-ink-mute">
                        {t("an.emailMe")}
                        <select className="field w-auto py-0.5 text-xs"
                                value={v.recipients.includes(uid) ? v.schedule : "none"}
                                onChange={(e) => setSchedule(v, e.target.value as View["schedule"])}>
                          <option value="none">{t("an.sched.none")}</option>
                          <option value="weekly">{t("an.sched.weekly")}</option>
                          <option value="monthly">{t("an.sched.monthly")}</option>
                        </select>
                      </label>
                    )}
                  </li>
                ))}
              </ul>
            ) : <p className="mb-3 text-xs text-ink-mute">{t("an.noView")}</p>}
            {canWrite && (
              <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (name.trim()) save.mutate(); }}>
                <input className="field flex-1 py-1" maxLength={80} placeholder={t("an.viewName")} value={name}
                       onChange={(e) => setName(e.target.value)} aria-label={t("an.viewName")} />
                <button type="submit" className="text-sm text-brand hover:underline" disabled={!name.trim() || save.isPending}>
                  {t("an.saveView")}
                </button>
              </form>
            )}
            <ErrorBanner error={save.error ?? update.error ?? remove.error} />
          </div>
        )}
      </div>
      <a href={csv} download className="rounded border border-line bg-paper-raised px-3 py-1.5 text-sm text-ink-soft hover:bg-paper-sunk">
        {t("an.exportCsv")}
      </a>
      <a href={print} target="_blank" rel="noopener" className="rounded border border-line bg-paper-raised px-3 py-1.5 text-sm text-ink-soft hover:bg-paper-sunk">
        {t("an.exportPdf")}
      </a>
    </div>
  );
}
