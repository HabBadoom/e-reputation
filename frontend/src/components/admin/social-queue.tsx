"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useI18n } from "@/components/providers";
import { Badge, Card, ErrorBanner, Spinner } from "@/components/ui";
import { api, type SourceSuggestion } from "@/lib/api";

// 2026-12-03: discovery candidates the platform agents decide on (clients never see them).
// Public groups are followed automatically; Facebook Pages and Instagram accounts wait here
// because their address cannot be told apart from a personal profile's.
export function SocialQueue() {
  const { t, fmtDate } = useI18n();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["admin-queue"], queryFn: () => api.get<SourceSuggestion[]>("/admin/social/suggestions?limit=200") });
  const decide = useMutation({
    mutationFn: ({ s, action, mode }: { s: SourceSuggestion; action: "accept" | "dismiss"; mode?: "terms" | "brand" }) =>
      api.post(`/admin/tenants/${s.tenant_id}/suggestions/${s.id}/${action}`, action === "accept" ? { match_mode: mode } : {}),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin-queue"] }),
  });
  return (
    <section className="space-y-3">
      <h2 className="text-lg font-semibold">{t("adm.social.title")}{q.data ? ` (${q.data.length})` : ""}</h2>
      <p className="max-w-3xl text-sm text-ink-soft">{t("adm.social.intro")}</p>
      <ErrorBanner error={q.error ?? decide.error} />
      {q.isLoading && <Spinner />}
      {q.data?.length === 0 && <p className="text-sm text-ink-mute">{t("adm.social.none")}</p>}
      {q.data && q.data.length > 0 && (
        <Card>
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
                <p className="mt-1 text-xs text-ink-soft">
                  <Link className="text-brand hover:underline" href={`/admin/organizations/${s.tenant_id}`}>{s.tenant_name}</Link>
                  {" · "}{s.brand_name} · {s.project_name} · {fmtDate(s.first_seen_at)}
                </p>
                {s.snippet && <p className="mt-1 line-clamp-2 text-xs text-ink-soft" dir="auto">{s.snippet}</p>}
                <p className="mt-1 text-xs text-signal-warn">{t("adm.social.check")}</p>
                <p className="mt-2 flex flex-wrap gap-3 text-xs">
                  <button className="text-brand hover:underline" disabled={decide.isPending}
                          onClick={() => decide.mutate({ s, action: "accept", mode: "terms" })}>{t("coverage.followTerms")}</button>
                  <button className="text-brand hover:underline" disabled={decide.isPending}
                          onClick={() => decide.mutate({ s, action: "accept", mode: "brand" })}>{t("coverage.followAll")}</button>
                  <button className="text-ink-soft hover:underline" disabled={decide.isPending}
                          onClick={() => decide.mutate({ s, action: "dismiss" })}>{t("coverage.dismiss")}</button>
                </p>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </section>
  );
}
