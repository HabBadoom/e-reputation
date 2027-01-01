"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { useI18n } from "@/components/providers";
import { TenantSocial } from "@/components/social-admin";
import { Badge, Button, Card, ErrorBanner, Field, Spinner } from "@/components/ui";
import { api, type AdminInvoice, type AdminPlan, type AdminSubscription, type AdminTenantDetail } from "@/lib/api";
import { fmtDay, fmtMoney, invoiceTone, parseMoney } from "@/lib/billing";
import type { MessageKey } from "@/lib/i18n";
import { useStaffCan } from "@/lib/session";

const STATUSES = ["trialing", "active", "past_due", "canceled", "expired"] as const;
const METHODS = ["bank_transfer", "ccp", "cheque", "cash", "card", "other"] as const;
const day = (iso: string | null) => (iso ? iso.slice(0, 10) : "");
const toIso = (d: string) => (d ? new Date(`${d}T00:00:00Z`).toISOString() : null);

// Operators only: the client never sees the AI budget nor why an analysis waits.
function AiBudgetCard({ d }: { d: AdminTenantDetail }) {
  const { t, fmtNum } = useI18n();
  const qc = useQueryClient();
  const canRequeue = useStaffCan("agents:manage");
  const b = d.ai_budget;
  const m = useMutation({
    mutationFn: () => api.post<{ queued: number }>(`/admin/tenants/${d.id}/ai-requeue`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin", "tenant", d.id] }),
  });
  if (!b) return null;
  const pct = b.share === null ? null : Math.min(100, Math.round(b.share * 100));
  const tone = pct === null ? "bg-brand" : pct >= 100 ? "bg-signal-neg" : pct >= 80 ? "bg-signal-warn" : "bg-brand";
  return (
    <Card title={t("adm.ai.title")}>
      <div className="space-y-3 text-sm">
        <p className="tabular-nums">
          <span className="text-lg font-semibold">{fmtNum(b.used)}</span>
          {" / "}{b.limit === null ? t("adm.ai.unlimited") : fmtNum(b.limit)} {t("adm.ai.calls")}
          {pct !== null && <span className="ms-2 text-ink-mute">({pct} %)</span>}
        </p>
        {pct !== null && (
          <div className="h-2 w-full rounded bg-paper-sunk" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
            <div className={`h-2 rounded ${tone}`} style={{ width: `${pct}%` }} />
          </div>
        )}
        <p className="text-xs text-ink-mute">{t("adm.ai.cost", { n: b.cost_per_mention })}</p>
        {b.blocked > 0 ? (
          <div className="flex flex-wrap items-center gap-3 rounded border border-signal-warn/40 bg-signal-warn/10 px-3 py-2">
            <span>{t("adm.ai.blocked", { n: b.blocked })}</span>
            {canRequeue && <Button variant="ghost" onClick={() => m.mutate()} disabled={m.isPending}>{t("adm.ai.requeue")}</Button>}
            {m.data && <span className="text-xs text-ink-mute">{m.data.queued ? t("adm.ai.queued", { n: m.data.queued }) : t("adm.ai.noRoom")}</span>}
          </div>
        ) : <p className="text-xs text-ink-mute">{t("adm.ai.none")}</p>}
        <ErrorBanner error={m.error} />
        <p className="text-xs text-ink-mute">{t("adm.ai.auto")}</p>
      </div>
    </Card>
  );
}

function SubscriptionCard({ id, sub }: { id: string; sub: AdminSubscription }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const plans = useQuery({ queryKey: ["admin", "plans"], queryFn: () => api.get<AdminPlan[]>("/admin/plans") });
  const init = () => ({ plan_key: sub.plan_key, status: sub.status, trial_ends_at: day(sub.trial_ends_at),
    current_period_start: day(sub.current_period_start), current_period_end: day(sub.current_period_end), ends_at: day(sub.ends_at),
    billing_interval: sub.billing_interval ?? "month", currency: sub.currency ?? "DZD", notes: sub.notes, terms: sub.terms,
    amount: sub.contract_amount_minor === null ? "" : (sub.contract_amount_minor / 100).toFixed(2) });
  const [f, setF] = useState(init);
  useEffect(() => setF(init()), [sub]); // eslint-disable-line react-hooks/exhaustive-deps
  const { amount, ...rest } = f;
  const badAmount = amount.trim() !== "" && parseMoney(amount) === null;
  const save = useMutation({
    mutationFn: () => api.patch(`/admin/tenants/${id}/subscription`, {
      ...rest, contract_amount_minor: amount.trim() === "" ? null : parseMoney(amount), trial_ends_at: toIso(f.trial_ends_at), current_period_start: toIso(f.current_period_start),
      current_period_end: toIso(f.current_period_end), ends_at: toIso(f.ends_at) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin"] }),
  });
  return (
    <Card title={t("adm.subscription")}>
      <form className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <label className="block"><span className="label">{t("adm.col.plan")}</span>
          <select className="field" value={f.plan_key} onChange={(e) => setF({ ...f, plan_key: e.target.value, amount: "" })}>
            {(plans.data ?? []).map((p) => <option key={p.key} value={p.key}>{p.name}{p.is_active ? "" : ` (${t("adm.inactive")})`}</option>)}
          </select></label>
        <label className="block"><span className="label">{t("adm.col.status")}</span>
          <select className="field" value={f.status} onChange={(e) => setF({ ...f, status: e.target.value as AdminSubscription["status"] })}>
            {STATUSES.map((s) => <option key={s} value={s}>{t(`bill.st.${s}`)}</option>)}
          </select></label>
        <label className="block"><span className="label">{t("bill.interval")}</span>
          <select className="field" value={f.billing_interval} onChange={(e) => setF({ ...f, billing_interval: e.target.value as "month" | "year" })}>
            <option value="month">{t("bill.monthly")}</option><option value="year">{t("bill.yearly")}</option>
          </select></label>
        <label className="block"><span className="label">{t("bill.f.currency")}</span>
          <select className="field" value={f.currency} onChange={(e) => setF({ ...f, currency: e.target.value })}>
            {["DZD", "EUR", "USD"].map((c) => <option key={c}>{c}</option>)}
          </select></label>
        <label className="block"><span className="label">{t("adm.trialEnd")}</span>
          <input type="date" className="field" value={f.trial_ends_at} onChange={(e) => setF({ ...f, trial_ends_at: e.target.value })} /></label>
        <label className="block"><span className="label">{t("adm.periodStart")}</span>
          <input type="date" className="field" value={f.current_period_start} onChange={(e) => setF({ ...f, current_period_start: e.target.value })} /></label>
        <label className="block"><span className="label">{t("adm.periodEnd")}</span>
          <input type="date" className="field" value={f.current_period_end} onChange={(e) => setF({ ...f, current_period_end: e.target.value })} /></label>
        <label className="block"><span className="label">{t("adm.endsAt")}</span>
          <input type="date" className="field" value={f.ends_at} onChange={(e) => setF({ ...f, ends_at: e.target.value })} /></label>
        <label className="block"><span className="label">{t("adm.contractAmount")}</span>
          <input className="field" inputMode="decimal" placeholder={t("adm.contractAmountHelp")} aria-label={t("adm.contractAmountHelp")} value={f.amount} aria-invalid={badAmount}
                 onChange={(e) => setF({ ...f, amount: e.target.value })} /></label>
        <label className="block sm:col-span-2"><span className="label">{t("adm.terms")}</span>
          <textarea className="field" rows={3} maxLength={4000} value={f.terms} onChange={(e) => setF({ ...f, terms: e.target.value })} /></label>
        <label className="block sm:col-span-2"><span className="label">{t("adm.notesInternal")}</span>
          <textarea className="field" rows={3} maxLength={2000} value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} /></label>
        <div className="flex flex-wrap items-center gap-3 sm:col-span-2 lg:col-span-4">
          <Button type="submit" disabled={save.isPending || badAmount}>{t("common.save")}</Button>
          {save.isSuccess && <span className="text-sm text-brand">{t("common.saved")}</span>}
          <span className="text-xs text-ink-mute">{t("adm.auditNote")}</span>
        </div>
      </form>
      <ErrorBanner error={save.error ?? plans.error} />
    </Card>
  );
}

type Line = { description: string; quantity: string; unit: string };
const emptyLine: Line = { description: "", quantity: "1", unit: "" };

function InvoiceEditor({ id, draft, onDone }: { id: string; draft?: AdminInvoice; onDone: () => void }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const [lines, setLines] = useState<Line[]>(draft ? draft.lines.map((l) => ({
    description: l.description, quantity: String(l.quantity), unit: (l.unit_minor / 100).toFixed(2) })) : [emptyLine]);
  const [meta, setMeta] = useState({ currency: draft?.currency ?? "DZD", locale: draft?.locale ?? "fr",
    tax_rate: draft ? String(draft.tax_rate) : "", stamp: draft ? (draft.stamp_duty_minor / 100).toFixed(2) : "",
    period_start: draft?.period_start ?? "", period_end: draft?.period_end ?? "", notes: draft?.notes ?? "" });
  const valid = lines.length > 0 && lines.every((l) => l.description.trim() && Number(l.quantity) > 0 && parseMoney(l.unit) !== null && l.unit);
  const body = () => ({
    currency: meta.currency, locale: meta.locale, notes: meta.notes,
    tax_rate: meta.tax_rate === "" ? null : Number(meta.tax_rate.replace(",", ".")),
    stamp_duty_minor: meta.stamp ? parseMoney(meta.stamp) ?? 0 : 0,
    period_start: meta.period_start || null, period_end: meta.period_end || null,
    lines: lines.map((l) => ({ description: l.description, quantity: Number(l.quantity.replace(",", ".")), unit_minor: parseMoney(l.unit) })),
  });
  const save = useMutation({
    mutationFn: () => draft ? api.put(`/admin/tenants/${id}/invoices/${draft.id}`, body()) : api.post(`/admin/tenants/${id}/invoices`, body()),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["admin"] }); onDone(); },
  });
  const set = (i: number, patch: Partial<Line>) => setLines(lines.map((l, j) => (j === i ? { ...l, ...patch } : l)));
  return (
    <form className="space-y-4 rounded border border-line p-4" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
      <div className="space-y-2">
        {lines.map((l, i) => (
          <div key={i} className="grid gap-2 sm:grid-cols-[1fr_80px_140px_auto]">
            <input className="field" placeholder={t("adm.lineDesc")} aria-label={t("adm.lineDesc")} value={l.description} onChange={(e) => set(i, { description: e.target.value })} />
            <input className="field" inputMode="decimal" aria-label={t("adm.qty")} value={l.quantity} onChange={(e) => set(i, { quantity: e.target.value })} />
            <input className="field" inputMode="decimal" placeholder={t("adm.unitHt")} aria-label={t("adm.unitHt")} value={l.unit} onChange={(e) => set(i, { unit: e.target.value })} />
            <button type="button" className="text-xs text-signal-neg hover:underline" disabled={lines.length === 1}
                    onClick={() => setLines(lines.filter((_, j) => j !== i))}>{t("common.delete")}</button>
          </div>
        ))}
        <button type="button" className="text-sm text-brand hover:underline" onClick={() => setLines([...lines, emptyLine])}>+ {t("adm.addLine")}</button>
      </div>
      <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
        <label className="block"><span className="label">{t("bill.f.currency")}</span>
          <select className="field" value={meta.currency} onChange={(e) => setMeta({ ...meta, currency: e.target.value })}>
            {["DZD", "EUR", "USD"].map((c) => <option key={c}>{c}</option>)}</select></label>
        <label className="block"><span className="label">{t("adm.lang")}</span>
          <select className="field" value={meta.locale} onChange={(e) => setMeta({ ...meta, locale: e.target.value })}>
            {(["fr", "ar", "en"] as const).map((l) => <option key={l} value={l}>{t(`lang.${l}`)}</option>)}</select></label>
        <label className="block"><span className="label">{t("adm.vat")}</span>
          <input className="field" inputMode="decimal" placeholder={t("adm.vatDefault")} aria-label={t("adm.vatDefault")} value={meta.tax_rate} onChange={(e) => setMeta({ ...meta, tax_rate: e.target.value })} /></label>
        <label className="block"><span className="label">{t("adm.stamp")}</span>
          <input className="field" inputMode="decimal" value={meta.stamp} onChange={(e) => setMeta({ ...meta, stamp: e.target.value })} /></label>
        <label className="block"><span className="label">{t("adm.periodStart")}</span>
          <input type="date" className="field" value={meta.period_start} onChange={(e) => setMeta({ ...meta, period_start: e.target.value })} /></label>
        <label className="block"><span className="label">{t("adm.periodEnd")}</span>
          <input type="date" className="field" value={meta.period_end} onChange={(e) => setMeta({ ...meta, period_end: e.target.value })} /></label>
      </div>
      <label className="block"><span className="label">{t("adm.notes")}</span>
        <input className="field" value={meta.notes} onChange={(e) => setMeta({ ...meta, notes: e.target.value })} /></label>
      <ErrorBanner error={save.error} />
      <div className="flex gap-2">
        <Button type="submit" disabled={!valid || save.isPending}>{t("adm.saveDraft")}</Button>
        <Button type="button" variant="ghost" onClick={onDone}>{t("common.cancel")}</Button>
      </div>
    </form>
  );
}

function InvoiceRow({ id, inv, missing }: { id: string; inv: AdminInvoice; missing: boolean }) {
  const { t, locale } = useI18n();
  const qc = useQueryClient();
  const [mode, setMode] = useState<"" | "edit" | "pay" | "void">("");
  const [pay, setPay] = useState({ method: "bank_transfer", reference: "", paid_at: "" });
  const [reason, setReason] = useState("");
  const base = `/admin/tenants/${id}/invoices/${inv.id}`;
  const done = () => { setMode(""); qc.invalidateQueries({ queryKey: ["admin"] }); };
  const issue = useMutation({ mutationFn: () => api.post(`${base}/issue`), onSuccess: done });
  const paid = useMutation({ mutationFn: () => api.post(`${base}/paid`, { ...pay, paid_at: toIso(pay.paid_at) }), onSuccess: done });
  const voidIt = useMutation({ mutationFn: () => api.post(`${base}/void`, { reason }), onSuccess: done });
  return (
    <li className="py-3">
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <span className="font-mono text-xs" dir="ltr">{inv.number ?? t("adm.draftNo")}</span>
        <Badge tone={invoiceTone(inv.status)}>{t(`bill.inv.${inv.status}` as MessageKey)}</Badge>
        <span className="tabular-nums font-medium">{fmtMoney(inv.total_minor, inv.currency, locale)}</span>
        <span className="text-ink-mute">{inv.issue_date ? `${fmtDay(inv.issue_date, locale)} → ${fmtDay(inv.due_date, locale)}` : fmtDay(inv.created_at, locale)}</span>
        <span className="ms-auto flex flex-wrap gap-3">
          <a className="text-brand hover:underline" href={`/api/v1${base}/pdf`}>{inv.status === "draft" ? t("adm.preview") : "PDF"}</a>
          {inv.status === "draft" && <>
            <button className="text-brand hover:underline" onClick={() => setMode(mode === "edit" ? "" : "edit")}>{t("adm.edit")}</button>
            <button className="font-medium text-brand hover:underline disabled:text-ink-mute" disabled={missing || issue.isPending}
                    title={missing ? t("adm.missingBuyer") : undefined}
                    onClick={() => { if (confirm(t("adm.issueConfirm"))) issue.mutate(); }}>{t("adm.issue")}</button>
            <button className="text-signal-neg hover:underline" onClick={() => voidIt.mutate()}>{t("common.delete")}</button>
          </>}
          {inv.status === "issued" && <>
            <button className="text-brand hover:underline" onClick={() => setMode(mode === "pay" ? "" : "pay")}>{t("adm.markPaid")}</button>
            <button className="text-signal-neg hover:underline" onClick={() => setMode(mode === "void" ? "" : "void")}>{t("adm.void")}</button>
          </>}
        </span>
      </div>
      <ul className="mt-1 text-xs text-ink-soft">
        {inv.lines.map((l, i) => <li key={i}>{l.description} — {l.quantity} × {fmtMoney(l.unit_minor, inv.currency, locale)}</li>)}
      </ul>
      {inv.status === "paid" && inv.paid_at && <p className="mt-1 text-xs text-ink-mute">{t("adm.paidOn", { date: fmtDay(inv.paid_at, locale), method: t(`adm.pm.${inv.payment_method ?? "other"}` as MessageKey) })}{inv.payment_reference ? ` · ${inv.payment_reference}` : ""}</p>}
      {inv.status === "void" && <p className="mt-1 text-xs text-ink-mute">{t("adm.voidedFor", { reason: inv.void_reason ?? "" })}</p>}
      <ErrorBanner error={issue.error ?? paid.error ?? voidIt.error} />
      {mode === "edit" && <div className="mt-3"><InvoiceEditor id={id} draft={inv} onDone={() => setMode("")} /></div>}
      {mode === "pay" && (
        <form className="mt-3 flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); paid.mutate(); }}>
          <select className="field !w-auto" value={pay.method} onChange={(e) => setPay({ ...pay, method: e.target.value })}>
            {METHODS.map((m) => <option key={m} value={m}>{t(`adm.pm.${m}`)}</option>)}</select>
          <input className="field !w-48" placeholder={t("adm.reference")} aria-label={t("adm.reference")} value={pay.reference} onChange={(e) => setPay({ ...pay, reference: e.target.value })} />
          <input type="date" className="field !w-auto" value={pay.paid_at} aria-label={t("adm.paidAt")} onChange={(e) => setPay({ ...pay, paid_at: e.target.value })} />
          <Button type="submit" variant="ghost" disabled={paid.isPending}>{t("adm.markPaid")}</Button>
        </form>
      )}
      {mode === "void" && (
        <form className="mt-3 flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); voidIt.mutate(); }}>
          <input className="field !w-72" placeholder={t("adm.voidReason")} aria-label={t("adm.voidReason")} value={reason} onChange={(e) => setReason(e.target.value)} />
          <Button type="submit" variant="danger" disabled={reason.trim().length < 3 || voidIt.isPending}>{t("adm.void")}</Button>
        </form>
      )}
    </li>
  );
}

function InvoicesCard({ d }: { d: AdminTenantDetail }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const [editing, setEditing] = useState(false);
  const fromSub = useMutation({
    mutationFn: () => api.post(`/admin/tenants/${d.id}/invoices`, { from_subscription: true }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin"] }),
  });
  return (
    <Card title={t("bill.invoices")} action={
      <div className="flex gap-2">
        <Button variant="ghost" disabled={fromSub.isPending} onClick={() => fromSub.mutate()}>{t("adm.fromSub")}</Button>
        <Button variant="ghost" onClick={() => setEditing(true)}>{t("adm.newInvoice")}</Button>
      </div>}>
      <ErrorBanner error={fromSub.error} />
      {d.missing_billing_fields.length > 0 && (
        <p className="mb-3 rounded border border-signal-warn/30 bg-signal-warn/10 px-3 py-2 text-sm text-signal-warn">
          {t("adm.missingBuyerList", { fields: d.missing_billing_fields.map((f) => t(`bill.f.${f}` as MessageKey)).join(", ") })}
        </p>
      )}
      {editing && <InvoiceEditor id={d.id} onDone={() => setEditing(false)} />}
      {d.invoices.length === 0 && !editing ? <p className="text-sm text-ink-mute">{t("bill.noInvoices")}</p> : (
        <ul className="divide-y divide-line">
          {d.invoices.map((i) => <InvoiceRow key={i.id} id={d.id} inv={i} missing={d.missing_billing_fields.length > 0} />)}
        </ul>
      )}
      <p className="mt-3 text-xs text-ink-mute">{t("adm.invoiceLegal")}</p>
    </Card>
  );
}

function RequestsCard({ d }: { d: AdminTenantDetail }) {
  const { t, fmtDate } = useI18n();
  const qc = useQueryClient();
  const decide = useMutation({
    mutationFn: (v: { rid: string; status: "done" | "declined" }) => api.post(`/admin/tenants/${d.id}/requests/${v.rid}`, { status: v.status }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin"] }),
  });
  if (d.requests.length === 0) return null;
  return (
    <Card title={t("adm.planRequests")}>
      <ul className="divide-y divide-line text-sm">
        {d.requests.map((r) => (
          <li key={r.id} className="flex flex-wrap items-center gap-3 py-2">
            {r.kind === "cancel" ? <>
              <span className="font-medium text-signal-neg">{t("adm.stopRequest")}</span>
              <span className="text-ink-soft">{t(`sub.why.${r.reason ?? "other"}` as MessageKey)}</span>
            </> : <>
              <span className="font-medium">{r.plan_key}</span>
              <span className="text-ink-soft">{t(r.billing_interval === "year" ? "bill.yearly" : "bill.monthly")}</span>
            </>}
            <Badge tone={r.status === "pending" ? "warn" : "neutral"}>{t(`adm.req.${r.status}` as MessageKey)}</Badge>
            <span className="text-xs text-ink-mute">{fmtDate(r.created_at)}</span>
            {r.message && <span className="w-full text-ink-soft">“{r.message}”</span>}
            {r.status === "pending" && (
              <span className="ms-auto flex gap-3">
                <button className="text-brand hover:underline" onClick={() => decide.mutate({ rid: r.id, status: "done" })}>{t(r.kind === "cancel" ? "adm.approveStop" : "adm.approvePlan")}</button>
                <button className="text-signal-neg hover:underline" onClick={() => decide.mutate({ rid: r.id, status: "declined" })}>{t("adm.decline")}</button>
              </span>
            )}
          </li>
        ))}
      </ul>
      <p className="mt-2 text-xs text-ink-mute">{t("adm.requestsHelp")}</p>
      <ErrorBanner error={decide.error} />
    </Card>
  );
}

// ---- Client sheet: details, limits, legal information, members, brands -------------------
function DetailsCard({ d }: { d: AdminTenantDetail }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const [f, setF] = useState({ name: d.name, status: d.status === "suspended" ? "suspended" : "active", default_locale: d.default_locale });
  const save = useMutation({
    mutationFn: () => api.patch(`/admin/tenants/${d.id}`, f),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin"] }),
  });
  return (
    <Card title={t("adm.sheet.details")}>
      <form className="grid gap-3 sm:grid-cols-3" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <Field label={t("adm.sheet.name")} required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
        <label><span className="label">{t("adm.sheet.status")}</span>
          <select className="field" value={f.status} onChange={(e) => setF({ ...f, status: e.target.value as "active" | "suspended" })}>
            <option value="active">{t("adm.sheet.active")}</option>
            <option value="suspended">{t("adm.sheet.suspended")}</option>
          </select>
        </label>
        <label><span className="label">{t("adm.sheet.locale")}</span>
          <select className="field" value={f.default_locale} onChange={(e) => setF({ ...f, default_locale: e.target.value as "fr" | "ar" | "en" })}>
            <option value="fr">Français</option><option value="ar">العربية</option><option value="en">English</option>
          </select>
        </label>
        <div className="sm:col-span-3 flex items-center gap-3">
          <Button type="submit" disabled={save.isPending}>{t("common.save")}</Button>
          {save.isSuccess && <span className="text-sm text-signal-pos">{t("common.saved")}</span>}
        </div>
      </form>
      {f.status === "suspended" && <p className="mt-2 text-xs text-signal-warn">{t("adm.sheet.suspendHelp")}</p>}
      <ErrorBanner error={save.error} />
    </Card>
  );
}

/** Each limit: the plan's, this client's own (empty = follows the plan, "∞" = no limit). */
function LimitsCard({ d }: { d: AdminTenantDetail }) {
  const { t, fmtNum } = useI18n();
  const qc = useQueryClient();
  const init = Object.fromEntries(d.limits.map((l) => [l.key, l.override === "inherit" ? "" : l.override === null ? "∞" : String(l.override)]));
  const [v, setV] = useState<Record<string, string>>(init);
  const save = useMutation({
    mutationFn: () => {
      const overrides: Record<string, number | null> = {};
      for (const [k, x] of Object.entries(v)) {
        const s = x.trim();
        if (s === "") continue;
        overrides[k] = s === "∞" ? null : Number(s);
      }
      return api.put(`/admin/tenants/${d.id}/limits`, { overrides });
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin"] }),
  });
  const show = (n: number | null | undefined) => (n === null || n === undefined ? "∞" : fmtNum(n));
  return (
    <Card title={t("adm.sheet.limits")}>
      <p className="mb-3 text-xs text-ink-mute">{t("adm.sheet.limitsHelp")}</p>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead><tr className="text-start text-xs text-ink-mute">
            <th className="py-1 text-start font-medium">{t("adm.sheet.limit")}</th>
            <th className="py-1 text-end font-medium">{t("adm.sheet.plan")}</th>
            <th className="py-1 text-end font-medium">{t("adm.sheet.override")}</th>
            <th className="py-1 text-end font-medium">{t("adm.sheet.used")}</th>
          </tr></thead>
          <tbody className="divide-y divide-line">
            {d.limits.map((l) => {
              const over = l.effective !== null && l.used !== null && l.used >= l.effective;
              return (
                <tr key={l.key}>
                  <td className="py-1.5">{t(`plan.${l.key}` as MessageKey)}</td>
                  <td className="py-1.5 text-end tabular-nums text-ink-soft">{show(l.plan)}</td>
                  <td className="py-1.5 text-end">
                    <input className="field ms-auto w-24 py-1 text-end tabular-nums" inputMode="numeric" placeholder="—"
                           value={v[l.key] ?? ""} aria-label={t("adm.sheet.override")}
                           onChange={(e) => setV({ ...v, [l.key]: e.target.value.replace(/[^0-9∞]/g, "") })} />
                  </td>
                  <td className={`py-1.5 text-end tabular-nums ${over ? "text-signal-neg" : ""}`}>
                    {l.used === null ? "—" : `${fmtNum(l.used)} / ${show(l.effective)}`}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <div className="mt-3 flex items-center gap-3">
        <Button disabled={save.isPending} onClick={() => save.mutate()}>{t("common.save")}</Button>
        {save.isSuccess && <span className="text-sm text-signal-pos">{t("common.saved")}</span>}
      </div>
      <ErrorBanner error={save.error} />
    </Card>
  );
}

const ACCOUNT_FIELDS = ["legal_name", "address", "city", "postal_code", "email", "phone", "rc", "nif", "nis", "article_imposition", "vat_number"] as const;

function AccountCard({ d }: { d: AdminTenantDetail }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const [f, setF] = useState<Record<string, string>>(() => ({
    ...Object.fromEntries(ACCOUNT_FIELDS.map((k) => [k, String(d.billing_account[k] ?? "")])),
    country: String(d.billing_account.country ?? "DZ"), currency: String(d.billing_account.currency ?? "DZD"),
  }));
  const save = useMutation({
    mutationFn: () => api.put(`/admin/tenants/${d.id}/billing-account`, f),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin"] }),
  });
  return (
    <Card title={t("bill.account")}>
      <form className="grid gap-3 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        {ACCOUNT_FIELDS.map((k) => (
          <Field key={k} label={t(`bill.f.${k}` as MessageKey)} dir="auto" value={f[k]}
                 onChange={(e) => setF({ ...f, [k]: e.target.value })} />
        ))}
        <div className="sm:col-span-2 flex items-center gap-3">
          <Button type="submit" disabled={save.isPending}>{t("common.save")}</Button>
          {save.isSuccess && <span className="text-sm text-signal-pos">{t("common.saved")}</span>}
        </div>
      </form>
      <ErrorBanner error={save.error} />
    </Card>
  );
}

/** Read-only identity and subscription, for the roles that change neither. */
function SummaryCard({ d }: { d: AdminTenantDetail }) {
  const { t } = useI18n();
  return (
    <Card title={t("adm.sheet.details")}>
      <dl className="grid gap-3 text-sm sm:grid-cols-3">
        {[[t("adm.sheet.status"), t(d.status === "suspended" ? "adm.sheet.suspended" : "adm.sheet.active")],
          [t("adm.col.plan"), d.subscription.plan_name],
          [t("adm.subscription"), t(`bill.st.${d.subscription.status}`)]].map(([k, v]) => (
          <div key={k}><dt className="text-xs text-ink-mute">{k}</dt><dd className="font-medium">{v}</dd></div>
        ))}
      </dl>
    </Card>
  );
}

function PeopleAndBrands({ d }: { d: AdminTenantDetail }) {
  const { t, fmtDate } = useI18n();
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Card title={`${t("adm.sheet.members")} (${d.members.length})`}>
        <ul className="divide-y divide-line text-sm">
          {d.members.map((m) => (
            <li key={m.id} className="flex flex-wrap items-center gap-2 py-1.5">
              <span className="font-medium">{m.name || m.email}</span>
              <span className="text-xs text-ink-mute">{m.email}</span>
              <Badge>{t(`role.${m.role}` as MessageKey)}</Badge>
              {m.status !== "active" && <Badge tone="warn">{m.status}</Badge>}
              <span className="ms-auto text-xs text-ink-mute">{m.last_login_at ? fmtDate(m.last_login_at) : "—"}</span>
            </li>
          ))}
        </ul>
      </Card>
      <Card title={`${t("adm.sheet.brands")} (${d.brands.length})`}>
        {d.brands.length === 0 ? <p className="text-sm text-ink-mute">{t("common.none")}</p> : (
          <ul className="divide-y divide-line text-sm">
            {d.brands.map((b) => (
              <li key={b.id} className="flex items-center justify-between py-1.5">
                <span className="font-medium" dir="auto">{b.name}</span>
                <span className="text-xs text-ink-mute tabular-nums">{b.products} {t("catalog.productsShort")} · {b.competitors} {t("catalog.competitorsShort")}</span>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}

export default function TenantAdminPage() {
  const { t, locale, fmtNum } = useI18n();
  const { id } = useParams<{ id: string }>();
  // The API sends each role only its part of the sheet; the cards follow.
  const edit = useStaffCan("customers:write");
  const money = useStaffCan("subscriptions:read");
  const technical = useStaffCan("agents:manage");
  const social = useStaffCan("social:manage");
  const mentions = useStaffCan("nlp:manage");
  const q = useQuery({ queryKey: ["admin", "tenant", id], queryFn: () => api.get<AdminTenantDetail>(`/admin/tenants/${id}`) });
  if (q.error) return <ErrorBanner error={q.error} />;
  if (!q.data) return <Spinner />;
  const d = q.data;
  const usageKeys = ["mentions_collected", "search_queries", "ai_calls", "ai_tokens", "reports_generated", "browser_missions", "agent_tasks", "emails_sent", "assistant_calls"];
  return (
    <div className="space-y-6">
      <div>
        <Link href="/admin/organizations" className="text-sm text-brand hover:underline"><span className="flip-rtl inline-block">←</span> {t("nav.a.organizations")}</Link>
        <h1 className="mt-1 text-xl font-semibold">{d.name}</h1>
        <p className="text-sm text-ink-mute"><bdi><code>{d.slug}</code></bdi> · <bdi>{fmtDay(d.created_at, locale)}</bdi></p>
        {mentions && <p className="mt-1 text-sm"><Link className="text-brand hover:underline" href={`/admin/mentions?tenant=${d.id}`}>{t("adm.m.open")}</Link></p>}
      </div>
      {edit ? <DetailsCard d={d} key={`details-${d.name}-${d.status}`} /> : <SummaryCard d={d} />}
      {money && <RequestsCard d={d} />}
      {money && <SubscriptionCard id={d.id} sub={d.subscription} />}
      {money && <LimitsCard d={d} key={`limits-${JSON.stringify(d.limits.map((l) => l.override))}`} />}
      <AiBudgetCard d={d} />
      {(money || technical) && <div className="grid gap-6 lg:grid-cols-2">
        <Card title={t("adm.usageMonth")}>
          <dl className="grid grid-cols-2 gap-3 text-sm">
            {usageKeys.map((k) => (
              <div key={k}><dt className="text-xs text-ink-mute">{t(`adm.u.${k}` as MessageKey)}</dt>
                <dd className="tabular-nums font-medium">{fmtNum(d.usage_month[k] ?? 0)}</dd></div>
            ))}
          </dl>
        </Card>
      </div>}
      {money && <AccountCard d={d} />}
      <PeopleAndBrands d={d} />
      {money && <InvoicesCard d={d} />}
      {social && <TenantSocial tenantId={d.id} />}
    </div>
  );
}
