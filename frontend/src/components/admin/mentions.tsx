"use client";

// Mentions of one client, handled by the AynPulse team: correct the analysis, set aside or
// restore, tags. These actions exist in the console only (the API refuses them elsewhere).
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { AnalysisBadges, AnalysisDetails, CorrectionForm, SENTIMENTS } from "@/components/analysis";
import { MentionDate } from "@/components/mention-date";
import { useI18n } from "@/components/providers";
import { TagEditor, useClientTags } from "@/components/admin/tags";
import { Badge, Button, Card, ErrorBanner, Spinner } from "@/components/ui";
import { api, type AdminTenantDetail, type Mention, type Page } from "@/lib/api";

const PAGE = 25;
const VIEWS = ["kept", "set_aside", "all"] as const;
const NONE = { brand_id: "", sentiment: "", zone: "", tag: "", q: "", status: "kept" };

export function ClientMentions() {
  const { t } = useI18n();
  const router = useRouter();
  const tenant = useSearchParams().get("tenant") ?? "";
  const clients = useQuery({ queryKey: ["admin", "tenants"], queryFn: () => api.get<{ tenant_id: string; name: string }[]>("/admin/tenants") });
  const sorted = [...(clients.data ?? [])].sort((a, b) => a.name.localeCompare(b.name));
  return (
    <div className="space-y-6">
      <Card>
        <label className="block max-w-md"><span className="label">{t("adm.m.client")}</span>
          <select className="field" value={tenant} onChange={(e) => router.replace(e.target.value ? `/admin/mentions?tenant=${e.target.value}` : "/admin/mentions")}>
            <option value="">{t("adm.m.choose")}</option>
            {sorted.map((c) => <option key={c.tenant_id} value={c.tenant_id}>{c.name}</option>)}
          </select></label>
        <ErrorBanner error={clients.error} />
        {tenant && <p className="mt-2 text-sm"><Link className="text-brand hover:underline" href={`/admin/organizations/${tenant}`}>{t("adm.m.sheet")}</Link></p>}
      </Card>
      {tenant && <List key={tenant} tenant={tenant} />}
    </div>
  );
}

function List({ tenant }: { tenant: string }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const base = `/admin/tenants/${tenant}`;
  const [f, setF] = useState(NONE);
  const [offset, setOffset] = useState(0);
  const set = (k: keyof typeof NONE, v: string) => { setOffset(0); setF({ ...f, [k]: v }); };
  const qs = new URLSearchParams(Object.entries(f).filter(([, v]) => v)).toString();
  const detail = useQuery({ queryKey: ["admin", "tenant", tenant], queryFn: () => api.get<AdminTenantDetail>(base) });
  const tags = useClientTags(base);
  const list = useQuery({
    queryKey: ["admin", "mentions", tenant, qs, offset],
    queryFn: () => api.get<Page<Mention>>(`${base}/mentions?${qs}&limit=${PAGE}&offset=${offset}`),
    placeholderData: keepPreviousData,
  });
  const backlog = useMutation({
    mutationFn: () => api.post<{ queued: number }>(`${base}/mentions/analyze`),
    onSuccess: () => setTimeout(() => void qc.invalidateQueries({ queryKey: ["admin", "mentions"] }), 5000),
  });
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div role="tablist" aria-label={t("relevance.view")} className="flex flex-wrap gap-2 border-b border-line">
          {VIEWS.map((v) => (
            <button key={v} type="button" role="tab" aria-selected={f.status === v} onClick={() => set("status", v)}
                    className={`-mb-px border-b-2 px-3 py-2 text-sm font-medium ${f.status === v ? "border-brand text-brand" : "border-transparent text-ink-soft hover:text-ink"}`}>
              {t(`relevance.view.${v}`)}
            </button>
          ))}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {backlog.data && <span className="text-xs text-ink-mute">{t("nlp.queued", { n: backlog.data.queued })}</span>}
          <Button variant="ghost" onClick={() => backlog.mutate()} disabled={backlog.isPending}>{t("nlp.analyzeBacklog")}</Button>
        </div>
      </div>
      <div className="card grid gap-3 p-4 sm:grid-cols-2 xl:grid-cols-4">
        <input className="field sm:col-span-2 xl:col-span-4" type="search" dir="auto" aria-label={t("mentions.search")} placeholder={t("mentions.search")}
               value={f.q} onChange={(e) => set("q", e.target.value)} />
        <select className="field" value={f.brand_id} onChange={(e) => set("brand_id", e.target.value)} aria-label={t("monitoring.brand")}>
          <option value="">{t("mentions.allBrands")}</option>
          {detail.data?.brands.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
        </select>
        <select className="field" value={f.sentiment} onChange={(e) => set("sentiment", e.target.value)} aria-label={t("dash.sentiment")}>
          <option value="">{t("nlp.allSentiments")}</option>
          {[...SENTIMENTS, "UNCERTAIN" as const].map((s) => <option key={s} value={s}>{t(`sent.${s}`)}</option>)}
        </select>
        <select className="field" value={f.zone} onChange={(e) => set("zone", e.target.value)} aria-label={t("zone.label")}>
          <option value="">{t("zone.label")} : {t("zone.all")}</option>
          {(["dz", "unknown", "foreign"] as const).map((z) => <option key={z} value={z}>{t(`zone.${z}`)}</option>)}
        </select>
        <select className="field" value={f.tag} onChange={(e) => set("tag", e.target.value)} aria-label={t("an.f.tags")}>
          <option value="">{t("adm.m.allTags")}</option>
          {tags.data?.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
        </select>
      </div>
      <ErrorBanner error={list.error ?? backlog.error ?? detail.error ?? tags.error} />
      {list.isLoading ? <Spinner /> : list.data && (
        <ul className="card divide-y divide-line">
          {list.data.items.length === 0 && <li className="p-5 text-sm text-ink-mute">{t("adm.m.empty")}</li>}
          {list.data.items.map((m) => <Row key={m.id} m={m} base={base} />)}
        </ul>
      )}
      {list.data && list.data.total > PAGE && (
        <div className="flex items-center gap-3 text-sm">
          <Button variant="ghost" aria-label={t("adm.m.prev")} disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}><span className="flip-rtl">←</span></Button>
          <span className="tabular-nums text-ink-soft">{offset + 1}–{Math.min(offset + PAGE, list.data.total)} / {list.data.total}</span>
          <Button variant="ghost" aria-label={t("adm.m.next")} disabled={offset + PAGE >= list.data.total} onClick={() => setOffset(offset + PAGE)}><span className="flip-rtl">→</span></Button>
        </div>
      )}
    </div>
  );
}

function Row({ m, base }: { m: Mention; base: string }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const [correcting, setCorrecting] = useState(false);
  const refresh = () => qc.invalidateQueries({ queryKey: ["admin", "mentions"] });
  const decide = useMutation({
    mutationFn: (about: "yes" | "no") => api.patch(`${base}/mentions/${m.id}/analysis`, { about_target: about }),
    onSuccess: refresh,
  });
  const reason = m.relevance !== "ok" ? m.relevance : m.analysis.corrected ? "human" : "ai";
  return (
    <li className="space-y-2 p-5">
      <p className="flex flex-wrap items-center gap-2 text-xs text-ink-mute">
        <span className="font-medium text-ink-soft" dir="ltr">{m.domain}</span>
        <span>· <MentionDate m={m} /></span>
        <span>· {t(`entity.${m.entity_type}`)} : <bdi>{m.entity_name}</bdi></span>
        {m.publisher && <span>· <bdi>{m.publisher}</bdi></span>}
      </p>
      {m.url
        ? <a href={m.url} target="_blank" rel="noopener noreferrer nofollow ugc" className="block font-medium hover:underline" dir="auto">{m.title || m.url}</a>
        : m.title && <p className="font-medium" dir="auto">{m.title}</p>}
      {m.original_text && <p className="text-sm leading-relaxed text-ink-soft" dir="auto">{m.original_text}</p>}
      <AnalysisDetails a={m.analysis} />
      <div className="flex flex-wrap items-center gap-2">
        {m.geo !== "unknown" && <Badge tone={m.geo === "dz" ? "brand" : "neutral"}>{t(`zone.${m.geo}`)}</Badge>}
        <AnalysisBadges a={m.analysis} />
        {m.set_aside && <Badge tone="warn">{t("relevance.setAside")} · {t(`relevance.${reason}`)}</Badge>}
      </div>
      <TagEditor base={base} mentionId={m.id} current={m.tags ?? []} onChange={refresh} />
      <div className="flex flex-wrap gap-4">
        <button type="button" className="text-sm text-brand hover:underline" disabled={decide.isPending} onClick={() => decide.mutate(m.set_aside ? "yes" : "no")}>
          {t(m.set_aside ? "relevance.restore" : "adm.m.setAside")}
        </button>
        {m.analysis.status === "done" && !correcting && (
          <button type="button" className="text-sm text-brand hover:underline" onClick={() => setCorrecting(true)}>{t("nlp.correct")}</button>
        )}
      </div>
      <ErrorBanner error={decide.error} />
      {correcting && <CorrectionForm url={`${base}/mentions/${m.id}/analysis`} a={m.analysis} onSaved={refresh} onDone={() => setCorrecting(false)} />}
    </li>
  );
}
