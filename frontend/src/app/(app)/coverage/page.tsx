"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { langLabel } from "@/components/analysis";
import { useI18n } from "@/components/providers";
import { Badge, Button, Card, ErrorBanner, Spinner } from "@/components/ui";
import { api, type CoverageInfo, type MonitoringProject } from "@/lib/api";

/** What AynPulse covers for a project, per network. Sources and how they are found are
 *  managed by the platform: the client only sees the result (one search). */
function CoverageView() {
  const { t, fmtDate } = useI18n();
  const params = useSearchParams();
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
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="lg:col-span-2">
            <Card title={t("coverage.channels")}>
              <ul className="divide-y divide-line">
                {c.data.channels.map((ch) => (
                  <li key={ch.key} className="flex flex-wrap items-start justify-between gap-3 py-3 text-sm">
                    <div>
                      <p className="flex items-center gap-2 font-medium">
                        {t(`coverage.channel.${ch.key}`)}
                        <Badge tone={ch.status === "active" ? "brand" : "neutral"}>
                          {t(ch.status === "active" ? "coverage.client.active" : "coverage.client.none")}
                        </Badge>
                      </p>
                      <p className="mt-0.5 text-xs text-ink-mute">{t(`coverage.what.${ch.key}`)}</p>
                    </div>
                    <div className="text-end text-xs text-ink-soft">
                      <p className="tabular-nums">{t("coverage.mentions30", { n: ch.mentions_30d })}</p>
                      {ch.last_success_at && <p className="text-ink-mute">{fmtDate(ch.last_success_at)}</p>}
                    </div>
                  </li>
                ))}
              </ul>
              <p className="mt-3 text-xs text-ink-mute">{t("coverage.zone", { langs: c.data.languages.map((l) => langLabel(l, t)).join(", ") })}</p>
            </Card>
          </div>
          <div className="space-y-6">
            <Card title={t("coverage.howTitle")}>
              <p className="text-sm text-ink-soft">{t("coverage.howText")}</p>
            </Card>
            <Card title={t("coverage.notReachable")}>
              <ul className="list-disc space-y-1 ps-5 text-sm text-ink-soft">
                {c.data.not_reachable.map((k) => <li key={k}>{t(`coverage.nr.${k}`)}</li>)}
              </ul>
            </Card>
          </div>
        </div>
      ))}
    </div>
  );
}

export default function CoveragePage() {
  return <Suspense><CoverageView /></Suspense>;
}
