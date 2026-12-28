"use client";

// Brand assistant: start a draft (company name + the brand names the client knows), list drafts.
import { useMutation, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { useI18n } from "@/components/providers";
import { Badge, Button, Card, ErrorBanner, Field, Spinner } from "@/components/ui";
import { api, type Brand, type CatalogDraft } from "@/lib/api";
import { useCan } from "@/lib/session";
import { STATUS_TONE } from "./status";

function Start() {
  const { t } = useI18n();
  const router = useRouter();
  const brandId = useSearchParams().get("brand");
  const brand = useQuery({ queryKey: ["brand", brandId], enabled: !!brandId,
                           queryFn: () => api.get<Brand>(`/brands/${brandId}`) });
  const [name, setName] = useState("");
  const [own, setOwn] = useState("");
  const start = useMutation({
    mutationFn: () => api.post<CatalogDraft>("/brand-assistant/drafts", {
      name: brand.data?.name ?? name, brand_id: brandId || null,
      own_brands: own.split(/[,،\n]/).map((x) => x.trim()).filter(Boolean),
    }),
    onSuccess: (d) => router.push(`/brands/assistant/${d.id}`),
  });
  return (
    <Card title={t("ba.start")}>
      <p className="mb-4 text-sm text-ink-soft">{t("ba.intro")}</p>
      <form className="grid gap-4 md:grid-cols-2" onSubmit={(e) => { e.preventDefault(); start.mutate(); }}>
        {brandId ? (
          <p className="text-sm md:col-span-2">{t("ba.completing")} <strong>{brand.data?.name ?? "…"}</strong></p>
        ) : (
          <Field label={t("ba.company")} required minLength={2} dir="auto" placeholder="Cevital"
                 value={name} onChange={(e) => setName(e.target.value)} />
        )}
        <label className="block md:col-span-2">
          <span className="label">{t("ba.ownBrands")}</span>
          <textarea className="field min-h-20" dir="auto" placeholder={t("ba.ownBrandsPlaceholder")} aria-label={t("ba.ownBrandsPlaceholder")}
                    value={own} onChange={(e) => setOwn(e.target.value)} />
          <span className="mt-1 block text-xs text-ink-mute">{t("ba.ownBrandsHint")}</span>
        </label>
        <div className="md:col-span-2"><ErrorBanner error={start.error} /></div>
        <div className="md:col-span-2">
          <Button type="submit" disabled={start.isPending}>{start.isPending ? t("ba.starting") : t("ba.go")}</Button>
          <span className="ms-3 text-xs text-ink-mute">{t("ba.nothingMonitored")}</span>
        </div>
      </form>
    </Card>
  );
}

function Drafts() {
  const { t, fmtDate } = useI18n();
  const q = useQuery({ queryKey: ["brand-assistant"], queryFn: () => api.get<CatalogDraft[]>("/brand-assistant/drafts") });
  if (q.isLoading) return <Spinner />;
  if (q.error) return <ErrorBanner error={q.error} />;
  if (!q.data?.length) return null;
  return (
    <Card title={t("ba.drafts")}>
      <ul className="divide-y divide-line">
        {q.data.map((d) => (
          <li key={d.id}>
            <Link href={`/brands/assistant/${d.id}`} className="flex items-center justify-between gap-3 py-2 hover:bg-paper-sunk">
              <span className="text-sm font-medium" dir="auto">{d.name}</span>
              <span className="flex items-center gap-3 text-xs text-ink-mute">
                {fmtDate(d.created_at)}
                <Badge tone={STATUS_TONE[d.status]}>{t(`ba.status.${d.status}`)}</Badge>
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </Card>
  );
}

export default function AssistantPage() {
  const { t } = useI18n();
  const canWrite = useCan("brands:write");
  return (
    <div className="space-y-6">
      <div>
        <Link href="/brands" className="text-sm text-brand hover:underline">← {t("brands.title")}</Link>
        <h1 className="mt-1 text-2xl font-semibold">{t("ba.title")}</h1>
      </div>
      {canWrite && <Suspense fallback={<Spinner />}><Start /></Suspense>}
      <Drafts />
    </div>
  );
}
