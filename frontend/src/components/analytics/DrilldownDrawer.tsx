"use client";

// Side panel listing the mentions of a clicked chart point: the point's filter as removable
// chips, the total, a paginated list (recent or most engaging first), sentiment correction.
// Escape and the overlay close it; focus stays inside and returns where it was.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { AnalysisBadges, CorrectionForm } from "@/components/analysis";
import { useI18n } from "@/components/providers";
import { ErrorBanner } from "@/components/ui";
import { DRILL_KEYS, drillQuery, isEmpty, withoutKey, type Drilldown, type DrillKey } from "@/lib/analytics/drilldown";
import { toApiQuery, type PageFilters } from "@/lib/analytics/filters";
import { fmtNumber } from "@/lib/analytics/format";
import type { DrilldownPage, Tag } from "@/lib/analytics/types";
import { api, type Mention } from "@/lib/api";
import type { MessageKey } from "@/lib/i18n";
import { useStaffCan } from "@/lib/session";
import { useOptionLabel } from "./labels";

const PAGE = 20;

export function DrilldownDrawer({ filters, point, title, onChange, onClose }: {
  filters: PageFilters;
  point: Drilldown;
  title: string;
  onChange: (d: Drilldown) => void;
  onClose: () => void;
}) {
  const { t, locale } = useI18n();
  const label = useOptionLabel();
  const panel = useRef<HTMLDivElement>(null);
  const [sort, setSort] = useState<"recent" | "engagement">("recent");
  const [pages, setPages] = useState(1);
  const qs = new URLSearchParams([...toApiQuery(filters), ...drillQuery(point)]);
  qs.set("sort", sort);
  qs.set("limit", String(PAGE * pages));
  const key = qs.toString();
  const q = useQuery({
    queryKey: ["analytics", "drilldown", key],
    queryFn: () => api.get<DrilldownPage>(`/analytics/drilldown?${key}`),
    placeholderData: (prev) => prev,
  });

  // focus: into the panel on open, trapped while open, back where it was on close
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null;
    panel.current?.querySelector<HTMLElement>("[data-autofocus]")?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") { e.preventDefault(); onClose(); return; }
      if (e.key !== "Tab" || !panel.current) return;
      const items = panel.current.querySelectorAll<HTMLElement>("a[href], button:not([disabled]), select, input, textarea, [tabindex]:not([tabindex='-1'])");
      if (!items.length) return;
      const first = items[0], last = items[items.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    };
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("keydown", onKey); before?.focus(); };
  }, [onClose]);

  const tags = useTags();
  const chip = (k: DrillKey): string => {
    const v = point[k];
    if (k === "source") {        // the author's name, never the identifier the network gives
      const first = q.data?.items[0];
      const name = String(v).startsWith("name:") ? String(v).slice(5) : first?.platform ? first.publisher : String(v);
      return `${t("an.d.source")}: ${name ?? "…"}`;
    }
    if (k === "tag") return `${t("an.d.tag")}: ${tags.data?.find((x) => x.id === v)?.name ?? "…"}`;
    if (k === "hashtag") return `${t("an.d.hashtag")}: #${String(v)}`;
    if (k === "emoji") return `${t("an.d.emoji")}: ${String(v)}`;
    if (k === "hour") return `${t("an.d.hour")}: ${String(v).padStart(2, "0")}:00`;
    if (k === "weekday") return `${t("an.d.weekday")}: ${t(`an.wd.${String(v)}` as MessageKey)}`;
    if (k === "day") return `${t("an.d.day")}: ${new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeZone: "UTC" }).format(new Date(`${String(v)}T00:00:00Z`))}`;
    return `${t(`an.d.${k}` as MessageKey)}: ${label(k, String(v))}`;
  };

  const data = q.data;
  return (
    <div className="fixed inset-0 z-50 flex justify-end" role="presentation">
      <div className="absolute inset-0 bg-black/40" onClick={onClose} aria-hidden />
      <div ref={panel} role="dialog" aria-modal="true" aria-labelledby="drill-title"
           className="relative flex h-full w-full max-w-xl flex-col bg-paper-raised shadow-2xl">
        <header className="space-y-2 border-b border-line px-5 py-4">
          <div className="flex items-start justify-between gap-3">
            <h2 id="drill-title" className="text-base font-semibold">{title}</h2>
            <button type="button" data-autofocus onClick={onClose} aria-label={t("common.close")}
                    className="rounded px-2 text-lg text-ink-mute hover:bg-paper-sunk">×</button>
          </div>
          {!isEmpty(point) && (
            <ul className="flex flex-wrap gap-1.5" aria-label={t("an.drillFilter")}>
              {DRILL_KEYS.filter((k) => point[k] !== undefined).map((k) => (
                <li key={k}>
                  <button type="button" onClick={() => onChange(withoutKey(point, k))}
                          aria-label={t("an.removeFilter", { f: chip(k) })}
                          className="flex items-center gap-1 rounded-full bg-brand-tint px-2 py-0.5 text-xs text-brand-strong">
                    {chip(k)} <span aria-hidden>×</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
          <div className="flex items-center justify-between text-sm">
            <p aria-live="polite" className="text-ink-soft">
              {data ? t("an.drillTotal", { n: fmtNumber(data.total, locale) }) : " "}
            </p>
            <label className="flex items-center gap-1.5 text-ink-soft">
              {t("an.sort")}
              <select className="field w-auto py-1" value={sort} onChange={(e) => { setSort(e.target.value as typeof sort); setPages(1); }}>
                <option value="recent">{t("an.sortRecent")}</option>
                <option value="engagement">{t("an.sortEngagement")}</option>
              </select>
            </label>
          </div>
        </header>
        <div className="flex-1 overflow-y-auto px-5 py-3">
          <ErrorBanner error={q.error} />
          {q.isLoading && <p className="py-8 text-center text-sm text-ink-mute">{t("common.loading")}</p>}
          {data && data.total === 0 && <p className="py-8 text-center text-sm text-ink-mute">{t("an.drillEmpty")}</p>}
          <ul className="divide-y divide-line">
            {data?.items.map((m) => <MentionRow key={m.id} m={m} />)}
          </ul>
          {data && data.items.length < data.total && (
            <div className="py-4 text-center">
              <button type="button" className="text-sm text-brand hover:underline" disabled={q.isFetching}
                      onClick={() => setPages(pages + 1)}>
                {q.isFetching ? t("common.loading") : t("an.more")}
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export function MentionRow({ m }: { m: Mention }) {
  const { t, fmtDate, locale } = useI18n();
  const label = useOptionLabel();
  const qc = useQueryClient();
  const team = useTeam();
  const [correct, setCorrect] = useState(false);
  const channel = m.platform ?? (m.connector === "rss" ? "rss" : m.connector === "social" ? "social" : "web");
  const engagement = m.engagement
    ? (m.engagement.reactions ?? m.engagement.likes ?? m.engagement.score ?? 0)
      + (m.engagement.comments ?? m.engagement.replies ?? 0) + (m.engagement.shares ?? 0)
    : null;
  return (
    <li className="py-3">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-ink-mute">
        <span className="rounded bg-paper-sunk px-1.5 py-0.5 text-ink-soft">{label("channel", channel)}</span>
        <span>{fmtDate(m.published_at ?? m.collected_at)}</span>
        <span>· {m.entity_name}</span>
        {m.domain && <span dir="auto">· {m.domain}</span>}
        {engagement !== null && <span>· {t("an.engagementN", { n: fmtNumber(engagement, locale, true) })}</span>}
      </div>
      {m.title && <p dir="auto" className="mt-1 text-sm font-medium">{m.title}</p>}
      <p dir="auto" className="mt-1 line-clamp-4 text-sm text-ink-soft">{m.original_text}</p>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <AnalysisBadges a={m.analysis} />
        {m.url && <a href={m.url} target="_blank" rel="noopener noreferrer" className="text-xs text-brand hover:underline">{t("an.open")}</a>}
        {team && m.analysed && !correct && (
          <button type="button" className="text-xs text-ink-mute hover:underline" onClick={() => setCorrect(true)}>{t("an.correct")}</button>
        )}
      </div>
      {correct && (
        <CorrectionForm id={m.id} a={m.analysis} onDone={() => { setCorrect(false); void qc.invalidateQueries({ queryKey: ["analytics"] }); }} />
      )}
      {team && <TagEditor mentionId={m.id} current={m.tags ?? []} />}
    </li>
  );
}

export const TAG_CLASS: Record<string, string> = {
  slate: "bg-slate-100 text-slate-700", green: "bg-emerald-100 text-emerald-800", red: "bg-red-100 text-red-800",
  amber: "bg-amber-100 text-amber-800", blue: "bg-sky-100 text-sky-800", violet: "bg-violet-100 text-violet-800",
  pink: "bg-pink-100 text-pink-800", teal: "bg-teal-100 text-teal-800",
};

/** Correcting an analysis and tags: the AynPulse team only, never the client (the API checks). */
export function useTeam() {
  return useStaffCan("nlp:manage");
}

export function useTags() {
  const enabled = useTeam();
  return useQuery({ enabled, queryKey: ["tags"], queryFn: () => api.get<Tag[]>("/tags"), staleTime: 60_000 });
}

/** The mention's tags: remove one, add an existing one or create a new one. */
function TagEditor({ mentionId, current }: { mentionId: string; current: { id: string; name: string; color: string }[] }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const tags = useTags();
  const [adding, setAdding] = useState(false);
  const [name, setName] = useState("");
  const done = () => { void qc.invalidateQueries({ queryKey: ["analytics"] }); void qc.invalidateQueries({ queryKey: ["tags"] }); };
  const link = useMutation({ mutationFn: (id: string) => api.put(`/mentions/${mentionId}/tags/${id}`, {}), onSuccess: done });
  const unlink = useMutation({ mutationFn: (id: string) => api.del(`/mentions/${mentionId}/tags/${id}`), onSuccess: done });
  const create = useMutation({
    mutationFn: async (n: string) => {
      const tag = await api.post<Tag>("/tags", { name: n, color: "blue" });
      await api.put(`/mentions/${mentionId}/tags/${tag.id}`, {});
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
