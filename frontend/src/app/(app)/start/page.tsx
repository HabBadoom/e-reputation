"use client";

import { useMutation } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { useI18n } from "@/components/providers";
import { Badge, Button, Card, ErrorBanner, Field } from "@/components/ui";
import {
  api, ApiError, type Brand, type FacebookDiscovery, type MonitoringProject, type NameVariant,
  type NameVariants,
} from "@/lib/api";
import { useCan } from "@/lib/session";

const LANGS = [["fr", "Français"], ["ar", "العربية"], ["ar-DZ", "Darija"], ["en", "English"], ["kab", "Taqbaylit"]] as const;
const MODES: FacebookDiscovery[] = ["suggest", "auto", "off"];

const lines = (s: string) => Array.from(new Set(s.split(/[\n,;]+/).map((x) => x.trim()).filter((x) => x.length >= 2)));

/** Three-step setup: the names to follow, competitors and exclusions, then where to look. */
export default function StartPage() {
  const { t } = useI18n();
  const router = useRouter();
  const canBrands = useCan("brands:write");
  const canMonitoring = useCan("monitoring:write");
  const canWrite = canBrands && canMonitoring;
  const brandRef = useRef<Brand | null>(null);   // a retry continues after the brand exists
  const [step, setStep] = useState(1);
  const [name, setName] = useState("");
  const [variants, setVariants] = useState<NameVariant[]>([]);
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [aiState, setAiState] = useState<NameVariants["ai"] | null>(null);
  const [extra, setExtra] = useState("");
  const [competitors, setCompetitors] = useState("");
  const [exclusions, setExclusions] = useState("");
  const [languages, setLanguages] = useState<string[]>(["fr", "ar", "ar-DZ"]);
  const [autoSocial, setAutoSocial] = useState(true);
  const [discovery, setDiscovery] = useState<FacebookDiscovery>("suggest");
  const [progress, setProgress] = useState("");

  const suggest = useMutation({
    mutationFn: () => api.post<NameVariants>("/onboarding/variants", { name: name.trim(), context: "brand" }),
    onSuccess: (r) => {
      setVariants(r.variants);
      setPicked(new Set(r.variants.map((v) => v.alias)));
      setAiState(r.ai);
    },
  });

  const create = useMutation({
    mutationFn: async () => {
      const chosen = variants.filter((v) => picked.has(v.alias));
      const known = new Set([name.trim().toLowerCase(), ...chosen.map((v) => v.alias.toLowerCase())]);
      const aliases = [
        ...chosen.map((v) => ({ alias: v.alias, kind: v.kind, script: v.script })),
        ...lines(extra).filter((a) => !known.has(a.toLowerCase())).map((alias) => ({ alias })),
      ];
      setProgress(t("start.progress.brand"));
      const brand = brandRef.current ?? await api.post<Brand>("/brands", { name: name.trim(), aliases });
      brandRef.current = brand;
      const comps = lines(competitors);
      setProgress(t("start.progress.competitors"));
      const once = async (p: Promise<unknown>) => {
        try { await p; } catch (e) { if (!(e instanceof ApiError && e.code === "duplicate")) throw e; }
      };
      for (const c of comps) await once(api.post(`/brands/${brand.id}/competitors`, { name: c }));
      for (const x of lines(exclusions)) await once(api.post(`/brands/${brand.id}/keywords`, { expression: x, kind: "exclude" }));
      setProgress(t("start.progress.project"));
      const project = await api.post<MonitoringProject>("/monitoring-projects", {
        name: t("start.projectName", { name: brand.name }), brand_id: brand.id, languages,
        include_competitors: comps.length > 0, auto_social: autoSocial, facebook_discovery: discovery,
      });
      setProgress(t("start.progress.run"));
      try {
        await api.post(`/monitoring-projects/${project.id}/runs`);
      } catch (e) {
        if (!(e instanceof ApiError)) throw e;   // the scheduler will run it anyway
      }
      return project;
    },
    onSuccess: (p) => router.push(`/coverage?project=${p.id}`),
    onSettled: () => setProgress(""),
  });

  if (!canWrite) return <p className="text-sm text-ink-mute">{t("start.noPermission")}</p>;
  const toggle = (a: string) => setPicked((s) => { const n = new Set(s); if (n.has(a)) n.delete(a); else n.add(a); return n; });
  const toggleLang = (l: string) => setLanguages((x) => x.includes(l) ? x.filter((y) => y !== l) : [...x, l]);

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">{t("start.title")}</h1>
        <p className="mt-1 text-sm text-ink-soft">{t("start.subtitle")}</p>
      </div>
      <ol className="flex gap-2 text-xs">
        {[1, 2, 3].map((n) => (
          <li key={n} className={`flex-1 rounded border px-3 py-2 ${n === step ? "border-brand bg-brand-tint text-brand-strong" : "border-line text-ink-mute"}`}>
            <span className="font-semibold">{n}.</span> {t(`start.step${n as 1 | 2 | 3}`)}
          </li>
        ))}
      </ol>

      {step === 1 && (
        <Card title={t("start.step1")}>
          <div className="space-y-4">
            <div className="flex flex-wrap items-end gap-3">
              <div className="min-w-64 flex-1">
                <Field label={t("start.brandName")} required value={name} dir="auto"
                       onChange={(e) => { setName(e.target.value); setVariants([]); setAiState(null); }} />
              </div>
              <Button type="button" variant="ghost" disabled={name.trim().length < 2 || suggest.isPending}
                      onClick={() => suggest.mutate()}>
                {t(suggest.isPending ? "start.suggesting" : "start.suggest")}
              </Button>
            </div>
            <ErrorBanner error={suggest.error} />
            {aiState && aiState !== "used" && <p className="text-xs text-signal-warn">{t(`start.ai.${aiState}`)}</p>}
            {variants.length > 0 && (
              <fieldset>
                <legend className="label">{t("start.variants")}</legend>
                <div className="flex flex-wrap gap-2">
                  {variants.map((v) => (
                    <label key={v.alias} className="flex items-center gap-1.5 rounded border border-line px-2 py-1 text-sm">
                      <input type="checkbox" checked={picked.has(v.alias)} onChange={() => toggle(v.alias)} />
                      <span dir="auto">{v.alias}</span>
                      <Badge tone={v.origin === "ai" ? "brand" : "neutral"}>{t(`start.script.${v.script}`)}</Badge>
                    </label>
                  ))}
                </div>
                <p className="mt-1 text-xs text-ink-mute">{t("start.variantsHint")}</p>
              </fieldset>
            )}
            <label className="block">
              <span className="label">{t("start.extraAliases")}</span>
              <textarea className="field min-h-20" dir="auto" value={extra} onChange={(e) => setExtra(e.target.value)}
                        placeholder="جازي, djezzy dz" />
              <span className="mt-1 block text-xs text-ink-mute">{t("start.extraAliasesHint")}</span>
            </label>
            <div className="flex justify-end">
              <Button type="button" disabled={name.trim().length < 2} onClick={() => setStep(2)}>{t("start.next")}</Button>
            </div>
          </div>
        </Card>
      )}

      {step === 2 && (
        <Card title={t("start.step2")}>
          <div className="space-y-4">
            <label className="block">
              <span className="label">{t("start.competitors")}</span>
              <textarea className="field min-h-20" dir="auto" value={competitors} onChange={(e) => setCompetitors(e.target.value)} />
              <span className="mt-1 block text-xs text-ink-mute">{t("start.competitorsHint")}</span>
            </label>
            <label className="block">
              <span className="label">{t("start.exclusions")}</span>
              <textarea className="field min-h-20" dir="auto" value={exclusions} onChange={(e) => setExclusions(e.target.value)} />
              <span className="mt-1 block text-xs text-ink-mute">{t("start.exclusionsHint")}</span>
            </label>
            <div className="flex justify-between">
              <Button type="button" variant="ghost" onClick={() => setStep(1)}>{t("start.back")}</Button>
              <Button type="button" onClick={() => setStep(3)}>{t("start.next")}</Button>
            </div>
          </div>
        </Card>
      )}

      {step === 3 && (
        <Card title={t("start.step3")}>
          <form className="space-y-5" onSubmit={(e) => { e.preventDefault(); create.mutate(); }}>
            <p className="rounded bg-paper-sunk p-3 text-sm">{t("start.zone")}</p>
            <fieldset>
              <legend className="label">{t("monitoring.languages")}</legend>
              <div className="flex flex-wrap gap-2">
                {LANGS.map(([code, label]) => (
                  <label key={code} className="flex items-center gap-1.5 rounded border border-line px-2 py-1 text-sm">
                    <input type="checkbox" checked={languages.includes(code)} onChange={() => toggleLang(code)} />{label}
                  </label>
                ))}
              </div>
            </fieldset>
            <label className="flex items-start gap-2 text-sm">
              <input type="checkbox" className="mt-1" checked={autoSocial} onChange={(e) => setAutoSocial(e.target.checked)} />
              <span>{t("auto.social")}<span className="block text-xs text-ink-mute">{t("auto.socialHint")}</span></span>
            </label>
            <fieldset className="space-y-1 text-sm">
              <legend className="label">{t("auto.discovery")}</legend>
              {MODES.map((m) => (
                <label key={m} className="flex items-start gap-2">
                  <input type="radio" name="discovery" className="mt-1" checked={discovery === m} onChange={() => setDiscovery(m)} />
                  <span>{t(`auto.discovery.${m}`)}</span>
                </label>
              ))}
            </fieldset>
            <ErrorBanner error={create.error} />
            {progress && <p className="text-sm text-ink-soft">{progress}</p>}
            <div className="flex justify-between">
              <Button type="button" variant="ghost" onClick={() => setStep(2)} disabled={create.isPending}>{t("start.back")}</Button>
              <Button type="submit" disabled={create.isPending || languages.length === 0}>{t("start.create")}</Button>
            </div>
          </form>
        </Card>
      )}
    </div>
  );
}
