"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { useI18n } from "@/components/providers";
import { Badge, Button, Card, ErrorBanner, Spinner } from "@/components/ui";
import {
  api, type ChannelStatus, type CoverageInfo, type DiscoveryResult, type FacebookDiscovery,
  type MonitoringProject, type SourceSuggestion,
} from "@/lib/api";
import { useCan } from "@/lib/session";

const TONE: Record<ChannelStatus, "brand" | "neutral" | "warn" | "neg"> = {
  active: "brand", no_source: "neutral", not_configured: "warn", blocked: "neg",
};

function Settings({ p }: { p: MonitoringProject }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const save = useMutation({
    mutationFn: (body: { auto_social?: boolean; facebook_discovery?: FacebookDiscovery }) =>
      api.patch(`/monitoring-projects/${p.id}`, body),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["projects"] }); qc.invalidateQueries({ queryKey: ["coverage", p.id] }); },
  });
  return (
    <Card title={t("auto.settings")}>
      <div className="space-y-4 text-sm">
        <label className="flex items-start gap-2">
          <input type="checkbox" className="mt-1" checked={p.auto_social} disabled={save.isPending}
                 onChange={(e) => save.mutate({ auto_social: e.target.checked })} />
          <span>{t("auto.social")}<span className="block text-xs text-ink-mute">{t("auto.socialHint")}</span></span>
        </label>
        <fieldset className="space-y-1">
          <legend className="label">{t("auto.discovery")}</legend>
          {(["suggest", "auto", "off"] as const).map((m) => (
            <label key={m} className="flex items-start gap-2">
              <input type="radio" name={`d-${p.id}`} className="mt-1" checked={p.facebook_discovery === m}
                     disabled={save.isPending} onChange={() => save.mutate({ facebook_discovery: m })} />
              <span>{t(`auto.discovery.${m}`)}</span>
            </label>
          ))}
        </fieldset>
        <ErrorBanner error={save.error} />
      </div>
    </Card>
  );
}

function Channels({ c }: { c: CoverageInfo }) {
  const { t, fmtDate } = useI18n();
  return (
    <Card title={t("coverage.channels")}>
      <ul className="divide-y divide-line">
        {c.channels.map((ch) => (
          <li key={ch.key} className="flex flex-wrap items-start justify-between gap-3 py-3 text-sm">
            <div>
              <p className="flex items-center gap-2 font-medium">
                {t(`coverage.channel.${ch.key}`)}
                <Badge tone={TONE[ch.status]}>{t(`coverage.status.${ch.status}`)}</Badge>
              </p>
              <p className="mt-0.5 text-xs text-ink-mute">
                {t(`coverage.how.${ch.key}`)}
                {ch.sources > 0 && <> · {t("coverage.sources", { n: ch.sources })}</>}
                {ch.auto_sources > 0 && <> · {t("coverage.autoSources", { n: ch.auto_sources })}</>}
                {ch.pending_suggestions > 0 && <> · <span className="text-brand">{t("coverage.pending", { n: ch.pending_suggestions })}</span></>}
              </p>
              {ch.note && <p className="mt-0.5 text-xs text-signal-warn" dir="ltr">{ch.note}</p>}
            </div>
            <div className="text-end text-xs text-ink-soft">
              <p className="tabular-nums">{t("coverage.mentions30", { n: ch.mentions_30d })}</p>
              {ch.last_success_at && <p className="text-ink-mute">{fmtDate(ch.last_success_at)}</p>}
            </div>
          </li>
        ))}
      </ul>
      <p className="mt-3 text-xs text-ink-mute">{t("coverage.zone", { langs: c.languages.join(", ") })}</p>
    </Card>
  );
}

function NotReachable({ c }: { c: CoverageInfo }) {
  const { t } = useI18n();
  return (
    <Card title={t("coverage.notReachable")}>
      <ul className="list-disc space-y-1 ps-5 text-sm text-ink-soft">
        {c.not_reachable.map((k) => <li key={k}>{t(`coverage.nr.${k}`)}</li>)}
      </ul>
    </Card>
  );
}

function Suggestions({ p, canWrite }: { p: MonitoringProject; canWrite: boolean }) {
  const { t, fmtDate } = useI18n();
  const qc = useQueryClient();
  const [last, setLast] = useState<DiscoveryResult | null>(null);
  const q = useQuery({
    queryKey: ["suggestions", p.id],
    queryFn: () => api.get<SourceSuggestion[]>(`/monitoring-projects/${p.id}/suggestions`),
  });
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["suggestions", p.id] });
    qc.invalidateQueries({ queryKey: ["coverage", p.id] });
    qc.invalidateQueries({ queryKey: ["social"] });
  };
  const decide = useMutation({
    mutationFn: ({ id, action, mode }: { id: string; action: "accept" | "dismiss"; mode?: "terms" | "brand" }) =>
      api.post(`/monitoring-projects/${p.id}/suggestions/${id}/${action}`, action === "accept" ? { match_mode: mode } : {}),
    onSuccess: refresh,
  });
  const discover = useMutation({
    mutationFn: () => api.post<DiscoveryResult>(`/monitoring-projects/${p.id}/discover`),
    onSuccess: (r) => { setLast(r); refresh(); },
  });
  return (
    <Card title={t("coverage.suggestions")} action={canWrite && p.facebook_discovery !== "off" && (
      <Button variant="ghost" onClick={() => discover.mutate()} disabled={discover.isPending}>
        {t(discover.isPending ? "coverage.searching" : "coverage.searchNow")}
      </Button>)}>
      <p className="mb-3 text-xs text-ink-mute">
        {t("coverage.suggestionsHint")}
        {p.discovery_at && <> {t("coverage.lastDiscovery", { date: fmtDate(p.discovery_at) })}</>}
      </p>
      <ErrorBanner error={discover.error ?? decide.error ?? q.error} />
      {last && (
        <p className="mb-3 text-sm text-ink-soft">
          {last.status === "ok"
            ? t("coverage.discovered", { n: last.new, again: last.seen_again, added: last.auto_added.length })
            : t(`coverage.discovery.${last.status}`)}
        </p>
      )}
      {!q.data ? <Spinner /> : q.data.length === 0 ? <p className="text-sm text-ink-mute">{t("coverage.noSuggestion")}</p> : (
        <ul className="-my-3 divide-y divide-line">
          {q.data.map((s) => (
            <li key={s.id} className="py-3 text-sm">
              <div className="flex flex-wrap items-center gap-2">
                <Badge>{t(`social.kind.${s.kind}`)}</Badge>
                <a href={s.url} target="_blank" rel="noopener noreferrer nofollow" className="font-medium hover:underline" dir="auto">
                  {s.title || s.url.replace(/^https:\/\/www\./, "")}
                </a>
                <span className="text-xs text-ink-mute">{t("coverage.hits", { n: s.hits })} · {s.terms.join(", ")}</span>
              </div>
              {s.snippet && <p className="mt-1 line-clamp-2 text-xs text-ink-soft" dir="auto">{s.snippet}</p>}
              {s.kind === "facebook_page" && <p className="mt-1 text-xs text-signal-warn">{t("coverage.pageCheck")}</p>}
              {canWrite && (
                <p className="mt-2 flex flex-wrap gap-3 text-xs">
                  <button className="text-brand hover:underline" disabled={decide.isPending}
                          onClick={() => decide.mutate({ id: s.id, action: "accept", mode: "terms" })}>{t("coverage.followTerms")}</button>
                  <button className="text-brand hover:underline" disabled={decide.isPending}
                          onClick={() => decide.mutate({ id: s.id, action: "accept", mode: "brand" })}>{t("coverage.followAll")}</button>
                  <button className="text-ink-soft hover:underline" disabled={decide.isPending}
                          onClick={() => decide.mutate({ id: s.id, action: "dismiss" })}>{t("coverage.dismiss")}</button>
                </p>
              )}
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function CoverageView() {
  const { t } = useI18n();
  const params = useSearchParams();
  const canWrite = useCan("sources:write");
  const canSettings = useCan("monitoring:write");
  const [id, setId] = useState(params.get("project") ?? "");
  const projects = useQuery({ queryKey: ["projects"], queryFn: () => api.get<MonitoringProject[]>("/monitoring-projects") });
  useEffect(() => { if (!id && projects.data?.[0]) setId(projects.data[0].id); }, [id, projects.data]);
  const p = projects.data?.find((x) => x.id === id);
  const c = useQuery({
    queryKey: ["coverage", id],
    queryFn: () => api.get<CoverageInfo>(`/monitoring-projects/${id}/coverage`),
    enabled: !!p,
  });
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">{t("coverage.title")}</h1>
          <p className="mt-1 max-w-3xl text-sm text-ink-soft">{t("coverage.subtitle")}</p>
        </div>
        {(projects.data?.length ?? 0) > 1 && (
          <select className="field !w-64" value={id} aria-label={t("social.project")} onChange={(e) => setId(e.target.value)}>
            {projects.data!.map((x) => <option key={x.id} value={x.id}>{x.name} — {x.brand_name}</option>)}
          </select>
        )}
      </div>
      <ErrorBanner error={projects.error ?? c.error} />
      {projects.data?.length === 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded border border-brand/30 bg-brand-tint px-5 py-4">
          <p className="text-sm text-brand-strong">{t("coverage.noProject")}</p>
          <Link href="/start"><Button>{t("start.cta")}</Button></Link>
        </div>
      )}
      {p && (!c.data ? <Spinner /> : (
        <>
          <div className="grid gap-6 lg:grid-cols-3">
            <div className="lg:col-span-2"><Channels c={c.data} /></div>
            <div className="space-y-6">
              {canSettings && <Settings p={p} />}
              <NotReachable c={c.data} />
            </div>
          </div>
          <Suggestions p={p} canWrite={canWrite} />
        </>
      ))}
    </div>
  );
}

export default function CoveragePage() {
  return <Suspense><CoverageView /></Suspense>;
}
