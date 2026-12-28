"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useI18n } from "@/components/providers";
import { Badge, Button, Card, ErrorBanner, Spinner } from "@/components/ui";
import { api, type ConnectorReview } from "@/lib/api";
import { type MessageKey } from "@/lib/i18n";

function ConnectorRow({ c }: { c: ConnectorReview }) {
  const { t, fmtDate } = useI18n();
  const qc = useQueryClient();
  const [status, setStatus] = useState(c.review_status);
  const [notes, setNotes] = useState(c.review_notes);
  const save = useMutation({
    mutationFn: () => api.patch(`/admin/connectors/${c.key}`, { review_status: status, review_notes: notes }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin", "connectors"] }),
  });
  const cats = Array.isArray(c.data_categories) ? c.data_categories.join(", ") : c.data_categories;
  return (
    <Card title={<span className="flex items-center gap-2">{c.name} <code className="text-xs text-ink-mute">{c.key}</code>
      <Badge tone={c.review_status === "approved" ? "brand" : c.review_status === "rejected" ? "neg" : "warn"}>{t(`adm.rev.${c.review_status}` as MessageKey)}</Badge></span>}>
      <dl className="grid gap-x-6 gap-y-2 text-sm md:grid-cols-2">
        <div><dt className="text-xs text-ink-mute">{t("adm.access")}</dt><dd>{c.access_method}</dd></div>
        <div><dt className="text-xs text-ink-mute">{t("adm.basis")}</dt><dd>{c.legal_basis}</dd></div>
        <div><dt className="text-xs text-ink-mute">{t("adm.data")}</dt><dd>{cats || "—"}</dd></div>
        <div><dt className="text-xs text-ink-mute">{t("adm.restrictions")}</dt><dd>{c.restrictions || "—"}</dd></div>
      </dl>
      {c.reviewed_at && <p className="mt-3 text-xs text-ink-mute">{t("adm.reviewedBy", { who: c.reviewed_by ?? "", date: fmtDate(c.reviewed_at) })}</p>}
      <form className="mt-4 grid gap-3 md:grid-cols-[200px_1fr_auto] md:items-end" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <label className="block"><span className="label">{t("adm.decision")}</span>
          <select className="field" value={status} onChange={(e) => setStatus(e.target.value as ConnectorReview["review_status"])}>
            {(["pending_legal_review", "approved", "rejected"] as const).map((s) => <option key={s} value={s}>{t(`adm.rev.${s}`)}</option>)}
          </select>
        </label>
        <label className="block"><span className="label">{t("adm.notes")}</span>
          <input className="field" value={notes} placeholder={t("adm.notesPlaceholder")} aria-label={t("adm.notesPlaceholder")} onChange={(e) => setNotes(e.target.value)} />
        </label>
        <Button type="submit" variant="ghost" disabled={save.isPending}>{t("common.save")}</Button>
      </form>
      <ErrorBanner error={save.error} />
    </Card>
  );
}

export function Connectors() {
  const { t } = useI18n();
  const q = useQuery({ queryKey: ["admin", "connectors"], queryFn: () => api.get<ConnectorReview[]>("/admin/connectors") });
  if (q.error) return <ErrorBanner error={q.error} />;
  if (!q.data) return <Spinner />;
  return (
    <div className="space-y-4">
      <p className="rounded border border-signal-warn/30 bg-signal-warn/10 px-3 py-2 text-sm text-signal-warn">{t("adm.legalFlag")}</p>
      {q.data.map((c) => <ConnectorRow key={c.key} c={c} />)}
    </div>
  );
}
