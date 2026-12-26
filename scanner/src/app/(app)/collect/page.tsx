"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { useI18n } from "@/components/providers";
import { Badge, Button, buttonClass, Card, ErrorBanner, Spinner } from "@/components/ui";
import { api, type CollectionSession } from "@/lib/api";
import type { MessageKey } from "@/lib/i18n";

// "Mes collectes en cours" (0.33.0, decision 2026-12-24): an agent works on several posts in
// parallel, one collection per post, each open in its own tab; at most 5 open at once. Reading
// and video cutting run on the server, so the agent moves on to the next post without waiting.
export default function OpenCollectionsPage() {
  const { t, fmtDate } = useI18n();
  const router = useRouter();
  const qc = useQueryClient();
  const open = useQuery({
    queryKey: ["sessions", "open"],
    queryFn: () => api.get<CollectionSession[]>("/sessions/open"),
    // Statuses (reading, cutting) follow by themselves while something is in progress.
    refetchInterval: (q) => (q.state.data?.some((s) => s.counters.reading || s.counters.videos) ? 5000 : 30000),
    refetchOnWindowFocus: true,
  });
  const create = useMutation({ mutationFn: () => api.post<CollectionSession>("/sessions") });
  useEffect(() => { document.title = `${t("open.title")} · Scanner`; }, [t]);

  const start = (newTab: boolean) => {
    // A tab opened before the request keeps the browser's pop-up blocker quiet.
    const tab = newTab ? window.open("about:blank", "_blank") : null;
    create.mutate(undefined, {
      onSuccess: (s) => {
        qc.invalidateQueries({ queryKey: ["sessions"] });
        if (tab) tab.location.href = `/collect/${s.id}`;
        else router.push(`/collect/${s.id}`);
      },
      onError: () => tab?.close(),
    });
  };
  const rows = open.data ?? [];
  const full = rows.length >= 5;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">{t("open.title")}</h1>
        <p className="mt-1 text-sm text-ink-soft">{t("open.subtitle")}</p>
      </div>
      <div className="flex flex-wrap gap-2">
        <Button disabled={create.isPending || full} onClick={() => start(false)}>{t("open.new")}</Button>
        <Button variant="ghost" disabled={create.isPending || full} onClick={() => start(true)}>
          {t("open.newTab")} ↗
        </Button>
      </div>
      {full && <p className="text-sm text-signal-warn">{t("open.full")}</p>}
      <ErrorBanner error={open.error ?? create.error} />
      {open.isLoading && <Spinner />}
      {!open.isLoading && !rows.length && <p className="text-sm text-ink-mute">{t("open.empty")}</p>}
      <div className="grid gap-3 sm:grid-cols-2">
        {rows.map((s) => <OpenCard key={s.id} s={s} fmtDate={fmtDate} />)}
      </div>
    </div>
  );
}

function stateOf(s: CollectionSession): { key: MessageKey; tone: "brand" | "warn" | "pos" | "neutral" } {
  const c = s.counters;
  if (c.videos) return { key: "open.state.cutting", tone: "brand" };
  if (c.reading) return { key: "open.state.reading", tone: "brand" };
  if (!c.items) return { key: "open.state.empty", tone: "neutral" };
  if (c.needs_review || c.failed) return { key: "open.state.toCheck", tone: "warn" };
  return { key: "open.state.ready", tone: "pos" };
}

function OpenCard({ s, fmtDate }: { s: CollectionSession; fmtDate: (d: string) => string }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const st = stateOf(s);
  const cancel = useMutation({
    mutationFn: () => api.post<CollectionSession>(`/sessions/${s.id}/cancel`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["sessions"] });
      qc.invalidateQueries({ queryKey: ["session", s.id] });
    },
  });
  return (
    <Card title={
      <span className="flex flex-wrap items-center gap-2">
        <span className="truncate">{s.title || s.brand_label || t("collect.untitled")}</span>
        <Badge tone={st.tone}>{t(st.key)}</Badge>
      </span>
    }>
      <p className="text-xs text-ink-mute">
        {t("collect.started", { date: fmtDate(s.created_at) })}
        {s.brand_label ? ` · ${t("open.brand", { brand: s.brand_label })}` : ""}
      </p>
      <p className="mt-2 text-sm text-ink-soft">
        {t("open.counts", { shots: s.counters.screenshots, links: s.counters.urls })}
        {s.counters.reading ? ` · ${t("open.reading", { n: s.counters.reading })}` : ""}
        {s.counters.videos ? ` · ${t("open.videos", { n: s.counters.videos })}` : ""}
      </p>
      {s.expires_soon && s.expires_at && (
        <p className="mt-2 text-xs text-signal-warn">{t("collect.expiresSoon", { date: fmtDate(s.expires_at) })}</p>
      )}
      <ErrorBanner error={cancel.error} />
      <div className="mt-4 flex flex-wrap gap-2">
        <Link href={`/collect/${s.id}`} className={buttonClass("primary")}>{t("open.open")} →</Link>
        <a href={`/collect/${s.id}`} target="_blank" rel="noopener" className={buttonClass("ghost")}>
          {t("open.openTab")} ↗
        </a>
        <Button variant="danger" disabled={cancel.isPending}
                onClick={() => { if (window.confirm(t("collect.cancelConfirm"))) cancel.mutate(); }}>
          {t("open.cancel")}
        </Button>
      </div>
    </Card>
  );
}
