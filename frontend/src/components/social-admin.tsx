"use client";

/**
 * Social sources of one organisation, managed by the platform agents from the administration
 * console (product-owner decision 2026-12-03: clients do not see or manage sources).
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useI18n } from "@/components/providers";
import { Badge, Button, Card, ErrorBanner, Spinner } from "@/components/ui";
import {
  api, type AdminCoverage, type AdminProject, type ChannelStatus, type Coverage, type DiscoveryResult,
  type FacebookDiscovery, type SocialKind, type SocialOverview, type SocialSource, type Source, type SourceSyncInfo,
} from "@/lib/api";
import type { MessageKey } from "@/lib/i18n";

const KINDS: { kind: SocialKind; input: "url" | "query" }[] = [
  { kind: "facebook_page", input: "url" }, { kind: "facebook_group", input: "url" },
  { kind: "instagram_profile", input: "url" }, { kind: "instagram_hashtag", input: "query" },
  { kind: "youtube_channel", input: "url" }, { kind: "youtube_search", input: "query" },
  { kind: "tiktok_profile", input: "query" }, { kind: "tiktok_hashtag", input: "query" },
  { kind: "tiktok_search", input: "query" }, { kind: "linkedin_company", input: "url" },
  { kind: "reddit_community", input: "query" }, { kind: "reddit_search", input: "query" },
];
const COVERAGE_TONE: Record<Coverage, "brand" | "neutral" | "warn" | "neg"> = {
  AVAILABLE: "brand", PARTIALLY_AVAILABLE: "neutral", PENDING_AUTHORIZATION: "warn",
  RESTRICTED: "warn", UNAVAILABLE: "neg", CONNECTOR_ERROR: "neg",
};
const SYNC_TONE: Record<SourceSyncInfo["status"], "brand" | "neutral" | "warn" | "neg"> = {
  queued: "neutral", running: "neutral", succeeded: "brand", partial: "warn", failed: "neg", skipped: "warn",
};
export const CHANNEL_TONE: Record<ChannelStatus, "brand" | "neutral" | "warn" | "neg"> = {
  active: "brand", no_source: "neutral", not_configured: "warn", blocked: "neg",
};

function Providers({ o }: { o: SocialOverview }) {
  const { t } = useI18n();
  return (
    <Card title={t("social.providers")}>
      <ul className="grid gap-3 md:grid-cols-2">
        {o.providers.map((p) => (
          <li key={p.key} className="rounded border border-line p-3 text-sm">
            <p className="mb-1 font-medium">{t(`social.provider.${p.key}`)}</p>
            <p className="mb-2 flex flex-wrap gap-1">
              <Badge tone={p.configured ? "brand" : "neutral"}>{t(p.configured ? "connectors.configured" : "connectors.notConfigured")}</Badge>
              <Badge tone={p.review_status === "approved" ? "brand" : p.review_status === "rejected" ? "neg" : "warn"}>
                {t(`connectors.review.${p.review_status}` as MessageKey)}
              </Badge>
            </p>
            <p className="text-xs text-ink-soft">{t(`social.providerNote.${p.key}`)}</p>
            {!p.allowed && p.note && <p className="mt-1 text-xs text-signal-warn" dir="ltr">{p.note}</p>}
            {p.problem && (
              <p role="alert" className="mt-2 rounded border border-signal-neg/40 p-2 text-xs text-signal-neg">
                {t("social.providerProblem")}{" "}
                <span dir="ltr">{p.problem}</span>
                {p.problem_at && <> · {new Date(p.problem_at).toLocaleString()}</>}
              </p>
            )}
          </li>
        ))}
      </ul>
    </Card>
  );
}

function Usage({ o }: { o: SocialOverview }) {
  const { t } = useI18n();
  return (
    <Card title={t("social.usage")}>
      <ul className="grid gap-x-8 gap-y-3 md:grid-cols-2">
        {o.usage.map((u) => {
          const pct = u.limit ? Math.min(100, Math.round((u.used / u.limit) * 100)) : 0;
          return (
            <li key={u.metric}>
              <div className="mb-1 flex justify-between gap-3 text-sm">
                <span>{t(`social.metric.${u.metric}`)}</span>
                <span className="tabular-nums text-ink-soft">
                  {u.used.toLocaleString()} / {u.limit === null ? t("plan.unlimited") : u.limit.toLocaleString()}
                </span>
              </div>
              {u.limit !== null && (
                <div className="h-1.5 rounded bg-paper-sunk">
                  <div className={`h-1.5 rounded ${pct >= 100 ? "bg-signal-neg" : pct >= 80 ? "bg-signal-warn" : "bg-brand"}`}
                       style={{ width: `${u.limit === 0 ? 100 : pct}%` }} />
                </div>
              )}
            </li>
          );
        })}
      </ul>
      <p className="mt-3 text-xs text-ink-mute">{t("social.usageNote")}</p>
    </Card>
  );
}

function Automation({ base, p }: { base: string; p: AdminProject }) {
  const { t, fmtDate } = useI18n();
  const qc = useQueryClient();
  const [last, setLast] = useState<DiscoveryResult | null>(null);
  const refresh = () => qc.invalidateQueries({ queryKey: ["admin-social", base] });
  const save = useMutation({
    mutationFn: (body: { auto_social?: boolean; facebook_discovery?: FacebookDiscovery }) =>
      api.patch(`${base}/monitoring-projects/${p.id}/automation`, body),
    onSuccess: refresh,
  });
  const discover = useMutation({
    mutationFn: () => api.post<DiscoveryResult>(`${base}/monitoring-projects/${p.id}/discover`),
    onSuccess: (r) => { setLast(r); refresh(); qc.invalidateQueries({ queryKey: ["admin-queue"] }); },
  });
  return (
    <Card title={t("auto.settings")} action={p.facebook_discovery !== "off" && (
      <Button variant="ghost" onClick={() => discover.mutate()} disabled={discover.isPending}>
        {t(discover.isPending ? "coverage.searching" : "coverage.searchNow")}
      </Button>)}>
      <div className="space-y-4 text-sm">
        <label className="flex items-start gap-2">
          <input type="checkbox" className="mt-1" checked={p.auto_social} disabled={save.isPending}
                 onChange={(e) => save.mutate({ auto_social: e.target.checked })} />
          <span>{t("auto.social")}<span className="block text-xs text-ink-mute">{t("auto.socialHint")}</span></span>
        </label>
        <fieldset className="space-y-1">
          <legend className="label">{t("auto.discovery")}</legend>
          {(["auto", "suggest", "off"] as const).map((m) => (
            <label key={m} className="flex items-start gap-2">
              <input type="radio" name={`d-${p.id}`} className="mt-1" checked={p.facebook_discovery === m}
                     disabled={save.isPending} onChange={() => save.mutate({ facebook_discovery: m })} />
              <span>{t(`auto.discovery.${m}`)}</span>
            </label>
          ))}
        </fieldset>
        <p className="text-xs text-ink-mute">
          {p.discovery_at ? t("coverage.lastDiscovery", { date: fmtDate(p.discovery_at) }) : t("coverage.neverDiscovered")}
        </p>
        {last && (
          <p className="text-sm text-ink-soft">
            {last.status === "ok"
              ? t("coverage.discovered", { n: last.new, again: last.seen_again, added: last.auto_added.length })
              : t(`coverage.discovery.${last.status}`)}
          </p>
        )}
        <ErrorBanner error={save.error ?? discover.error} />
      </div>
    </Card>
  );
}

function AgentCoverage({ base, projectId }: { base: string; projectId: string }) {
  const { t, fmtDate } = useI18n();
  const c = useQuery({
    queryKey: ["admin-social", base, "coverage", projectId],
    queryFn: () => api.get<AdminCoverage>(`${base}/monitoring-projects/${projectId}/coverage`),
  });
  if (!c.data) return c.error ? <ErrorBanner error={c.error} /> : <Spinner />;
  return (
    <Card title={t("coverage.channels")}>
      <ul className="divide-y divide-line">
        {c.data.channels.map((ch) => (
          <li key={ch.key} className="flex flex-wrap items-start justify-between gap-3 py-2.5 text-sm">
            <div>
              <p className="flex items-center gap-2 font-medium">
                {t(`coverage.channel.${ch.key}`)}
                <Badge tone={CHANNEL_TONE[ch.status]}>{t(`coverage.status.${ch.status}`)}</Badge>
              </p>
              <p className="mt-0.5 text-xs text-ink-mute">
                {t(`coverage.how.${ch.key}`)}
                {ch.sources > 0 && <> · {t("coverage.sources", { n: ch.sources })}</>}
                {ch.auto_sources > 0 && <> · {t("coverage.autoSources", { n: ch.auto_sources })}</>}
                {ch.pending_suggestions > 0 && <> · <span className="text-brand">{t("coverage.pending", { n: ch.pending_suggestions })}</span></>}
                {ch.scanner_30d > 0 && <> · {t("coverage.scanner30", { n: ch.scanner_30d })}</>}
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
    </Card>
  );
}

function AddSocialSource({ base, projectId }: { base: string; projectId: string }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const [f, setF] = useState({ kind: "facebook_group" as SocialKind, value: "", name: "", match_mode: "terms" as "terms" | "brand" });
  const input = KINDS.find((k) => k.kind === f.kind)!.input;
  const add = useMutation({
    mutationFn: () => api.post<SocialSource>(`${base}/social-sources`, {
      project_id: projectId, kind: f.kind, name: f.name, match_mode: f.match_mode,
      ...(input === "url" ? { url: f.value } : { query: f.value }),
    }),
    onSuccess: () => { setF({ ...f, value: "", name: "" }); qc.invalidateQueries({ queryKey: ["admin-social", base] }); },
  });
  return (
    <Card title={t("social.add")}>
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
        <div className="grid gap-3 md:grid-cols-2">
          <label className="block"><span className="label">{t("social.kind")}</span>
            <select className="field" value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value as SocialKind, value: "" })}>
              {KINDS.map((k) => <option key={k.kind} value={k.kind}>{t(`social.kind.${k.kind}`)}</option>)}
            </select>
          </label>
          <label className="block"><span className="label">{t(input === "url" ? "social.url" : "social.query")}</span>
            <input className="field" required value={f.value} dir="ltr" placeholder={t(`social.placeholder.${f.kind}`)}
                   onChange={(e) => setF({ ...f, value: e.target.value })} />
          </label>
        </div>
        <fieldset className="space-y-1 text-sm">
          <legend className="label">{t("social.matchMode")}</legend>
          {(["terms", "brand"] as const).map((m) => (
            <label key={m} className="flex items-start gap-2">
              <input type="radio" name="match_mode" className="mt-1" checked={f.match_mode === m} onChange={() => setF({ ...f, match_mode: m })} />
              <span>{t(`social.match.${m}`)}</span>
            </label>
          ))}
        </fieldset>
        <div className="flex flex-wrap items-end gap-3">
          <label className="block"><span className="label">{t("social.name")}</span>
            <input className="field !w-64" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
          </label>
          <Button type="submit" disabled={add.isPending || !f.value.trim()}>{t("common.add")}</Button>
        </div>
        <p className="text-xs text-ink-mute">{t(`social.hint.${f.kind}`)}</p>
        <ErrorBanner error={add.error} />
      </form>
    </Card>
  );
}

function SyncHistory({ base, id }: { base: string; id: string }) {
  const { t, fmtDate } = useI18n();
  const q = useQuery({ queryKey: ["admin-social", base, "syncs", id], queryFn: () => api.get<SourceSyncInfo[]>(`${base}/social-sources/${id}/syncs`) });
  if (!q.data) return q.error ? <ErrorBanner error={q.error} /> : <Spinner />;
  if (q.data.length === 0) return <p className="text-sm text-ink-mute">{t("social.noSync")}</p>;
  return (
    <div className="-mx-5 overflow-x-auto">
      <table className="w-full text-xs">
        <thead className="text-ink-mute">
          <tr className="border-b border-line">
            {["date", "stage", "status", "fetched", "new", "known", "billed", "cost"].map((h) => (
              <th key={h} className="px-5 py-1.5 text-start font-medium">{t(`social.col.${h}` as MessageKey)}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {q.data.map((s) => (
            <tr key={s.id} className="border-b border-line align-top last:border-0">
              <td className="px-5 py-1.5">{fmtDate(s.created_at)}<br /><span className="text-ink-mute">{t(`social.trigger.${s.trigger}`)}</span></td>
              <td className="px-5 py-1.5">{t(`social.stage.${s.stage}`)}</td>
              <td className="px-5 py-1.5">
                <Badge tone={SYNC_TONE[s.status]}>{t(`social.status.${s.status}`)}</Badge>
                {s.error && <p className="mt-1 max-w-xs text-ink-soft" dir="ltr">{s.error}</p>}
              </td>
              <td className="px-5 py-1.5 tabular-nums">
                {s.items_fetched}{s.items_unreadable > 0 && <span className="text-signal-warn"> ({t("social.unreadable", { n: s.items_unreadable })})</span>}
              </td>
              <td className="px-5 py-1.5 tabular-nums">{s.mentions_new}</td>
              <td className="px-5 py-1.5 tabular-nums">{s.mentions_known}</td>
              <td className="px-5 py-1.5 tabular-nums">{s.provider === "youtube" ? t("social.units", { n: s.api_units }) : s.results_billed}</td>
              <td className="px-5 py-1.5 tabular-nums" dir="ltr">{s.provider_cost_usd === null ? "—" : `$${s.provider_cost_usd.toFixed(3)}`}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function SourceRow({ base, s }: { base: string; s: SocialSource }) {
  const { t, fmtDate } = useI18n();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const refresh = () => { qc.invalidateQueries({ queryKey: ["admin-social", base] }); };
  const sync = useMutation({ mutationFn: () => api.post(`${base}/social-sources/${s.id}/sync`), onSuccess: () => { setOpen(true); setTimeout(refresh, 4000); refresh(); } });
  const toggle = useMutation({ mutationFn: () => api.patch(`${base}/social-sources/${s.id}`, { enabled: !s.enabled }), onSuccess: refresh });
  const del = useMutation({ mutationFn: () => api.del(`${base}/social-sources/${s.id}`), onSuccess: refresh });
  const label = s.name || (s.query ? s.query : s.url.replace(/^https:\/\/(www\.)?/, ""));
  return (
    <li className="py-4">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <Badge>{t(`social.kind.${s.kind}`)}</Badge>
        <a href={s.url} target="_blank" rel="noopener noreferrer nofollow" className="font-medium hover:underline" dir="auto">{label}</a>
        <Badge tone={COVERAGE_TONE[s.coverage_status]}>{t(`coverage.${s.coverage_status}`)}</Badge>
        {s.discovered_via === "auto" && <Badge tone="brand">{t("auto.badge")}</Badge>}
        {s.discovered_via === "facebook_discovery" && <Badge tone="brand">{t("auto.discovered")}</Badge>}
        {!s.enabled && <Badge tone="neutral">{t("social.disabled")}</Badge>}
        <span className="ms-auto flex flex-wrap gap-3 text-xs">
          <button className="text-brand hover:underline disabled:text-ink-mute" disabled={!s.enabled || sync.isPending} onClick={() => sync.mutate()}>{t("social.syncNow")}</button>
          <button className="text-brand hover:underline" onClick={() => setOpen(!open)}>{t(open ? "monitoring.hide" : "social.history")}</button>
          <button className="text-brand hover:underline" onClick={() => toggle.mutate()}>{t(s.enabled ? "social.disable" : "social.enable")}</button>
          <button className="text-signal-neg hover:underline" onClick={() => { if (confirm(t("social.deleteConfirm"))) del.mutate(); }}>{t("common.delete")}</button>
        </span>
      </div>
      <p className="mt-1 text-xs text-ink-mute">
        {t(`social.match.short.${s.match_mode}`)} · {t("social.mentionsCount", { n: s.mentions_count })}
        {" · "}{s.last_synced_at ? t("social.lastSync", { date: fmtDate(s.last_synced_at) }) : t("social.neverSynced")}
        {s.enabled && s.next_sync_at && <> · {t("social.nextSync", { date: fmtDate(s.next_sync_at) })}</>}
        {s.pending_comment_posts > 0 && <> · {t("social.pendingComments", { n: s.pending_comment_posts })}</>}
      </p>
      {s.last_error && <p className="mt-1 text-xs text-signal-warn" dir="ltr">{s.last_error}</p>}
      <ErrorBanner error={sync.error ?? toggle.error ?? del.error} />
      {open && <div className="mt-3"><SyncHistory base={base} id={s.id} /></div>}
    </li>
  );
}

/** Everything the agents manage for one organisation: automation, coverage, sources. */
/** Websites the web search registered on its own (a mention was found there). The client never
 * sees them; every collection keeps the list up to date. */
function AutoWebsites({ base }: { base: string }) {
  const { t } = useI18n();
  const q = useQuery({ queryKey: ["admin-social", base, "websites"], queryFn: () => api.get<Source[]>(`${base}/websites`) });
  return (
    <Card title={t("social.autoWebsites")}>
      <p className="mb-3 text-xs text-ink-soft">{t("social.autoWebsitesHint")}</p>
      <ErrorBanner error={q.error} />
      {!q.data ? <Spinner /> : q.data.length === 0 ? <p className="text-sm text-ink-mute">{t("social.autoWebsitesEmpty")}</p> : (
        <ul className="-my-2 divide-y divide-line text-sm">
          {q.data.map((s) => (
            <li key={s.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
              <a href={s.url} target="_blank" rel="noreferrer noopener" className="font-medium hover:underline" dir="ltr">{s.domain}</a>
              <span className="flex flex-wrap items-center gap-2 text-xs text-ink-soft">
                <span className="tabular-nums">{t("social.autoWebsitesMentions", { n: s.mentions_count })}</span>
                {s.last_collected_at && <span>{new Date(s.last_collected_at).toLocaleDateString()}</span>}
                <Badge tone={COVERAGE_TONE[s.coverage_status]}>{t(`coverage.${s.coverage_status}`)}</Badge>
              </span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

export function TenantSocial({ tenantId }: { tenantId: string }) {
  const { t } = useI18n();
  const base = `/admin/tenants/${tenantId}`;
  const [project, setProject] = useState("");
  const projects = useQuery({ queryKey: ["admin-social", base, "projects"], queryFn: () => api.get<AdminProject[]>(`${base}/monitoring-projects`) });
  useEffect(() => { if (!project && projects.data?.[0]) setProject(projects.data[0].id); }, [project, projects.data]);
  const q = useQuery({
    queryKey: ["admin-social", base, "sources", project],
    queryFn: () => api.get<SocialOverview>(`${base}/social-sources?project_id=${project}`),
    enabled: !!project,
    refetchInterval: (query) => (query.state.data?.sources.some((s) => s.last_sync && ["queued", "running"].includes(s.last_sync.status)) ? 5000 : false),
  });
  const p = projects.data?.find((x) => x.id === project);
  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold">{t("social.title")}</h2>
          <p className="mt-1 max-w-3xl text-sm text-ink-soft">{t("social.agentSubtitle")}</p>
        </div>
        {(projects.data?.length ?? 0) > 0 && (
          <select className="field !w-64" value={project} aria-label={t("social.project")} onChange={(e) => setProject(e.target.value)}>
            {projects.data!.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
          </select>
        )}
      </div>
      <ErrorBanner error={projects.error ?? q.error} />
      {projects.data?.length === 0 && <p className="text-sm text-ink-mute">{t("social.needProject")}</p>}
      {p && (
        <>
          <div className="grid gap-6 lg:grid-cols-3">
            <div className="lg:col-span-2"><AgentCoverage base={base} projectId={p.id} /></div>
            <Automation base={base} p={p} />
          </div>
          {!q.data ? <Spinner /> : (
            <>
              <div className="grid gap-6 lg:grid-cols-2">
                <Providers o={q.data} />
                <Usage o={q.data} />
              </div>
              <AutoWebsites base={base} />
              <AddSocialSource base={base} projectId={p.id} />
              <Card title={t("social.list")}>
                {q.data.sources.length === 0 ? <p className="text-sm text-ink-mute">{t("social.empty")}</p> : (
                  <ul className="-my-4 divide-y divide-line">
                    {q.data.sources.map((s) => <SourceRow key={s.id} base={base} s={s} />)}
                  </ul>
                )}
              </Card>
              <p className="text-xs text-ink-mute">{t("social.limits")}</p>
            </>
          )}
        </>
      )}
    </section>
  );
}
