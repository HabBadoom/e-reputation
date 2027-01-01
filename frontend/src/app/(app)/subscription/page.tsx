"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useI18n } from "@/components/providers";
import { Badge, Button, Card, ErrorBanner, Field, fieldErrors, Spinner } from "@/components/ui";
import { api, type BillingAccount, type BillingOverview, type PublicPlan, type SubscriptionStatus } from "@/lib/api";
import type { MessageKey } from "@/lib/i18n";
import { amountDue, CANCEL_REASONS, clientInvoiceTone, fmtDay, fmtMoney, USAGE_ROWS } from "@/lib/billing";
import { useCan } from "@/lib/session";

const ACCOUNT_FIELDS: (keyof BillingAccount)[] = [
  "legal_name", "address", "city", "postal_code", "email", "phone", "rc", "nif", "nis",
  "article_imposition", "vat_number",
];
const statusTone = (s: SubscriptionStatus) =>
  s === "active" ? "brand" : s === "trialing" ? "neutral" : s === "past_due" ? "warn" : "neg";

function UsageBar({ label, used, limit }: { label: string; used: number; limit: number | null | undefined }) {
  const { t, fmtNum } = useI18n();
  const pct = limit ? Math.min(100, Math.round((used / limit) * 100)) : 0;
  return (
    <li>
      <div className="mb-1 flex justify-between gap-3 text-sm">
        <span>{label}</span>
        <span className="shrink-0 whitespace-nowrap tabular-nums text-ink-soft">
          {fmtNum(used)} / {limit === null || limit === undefined ? t("plan.unlimited") : fmtNum(limit)}
        </span>
      </div>
      {limit !== null && limit !== undefined && (
        <div className="h-1.5 rounded bg-paper-sunk">
          <div className={`h-1.5 rounded ${pct >= 100 ? "bg-signal-neg" : pct >= 80 ? "bg-signal-warn" : "bg-brand"}`}
               style={{ width: `${limit === 0 ? 100 : pct}%` }} />
        </div>
      )}
    </li>
  );
}

function ContractCard({ b }: { b: BillingOverview }) {
  const { t, locale } = useI18n();
  const s = b.subscription;
  const trial = b.plan.status === "trialing";
  const period = s.period_start || s.period_end
    ? `${fmtDay(s.period_start, locale)} – ${fmtDay(s.period_end, locale)}` : t("sub.notSet");
  const facts: [string, string, string?][] = [
    [t("sub.start"), fmtDay(s.started_at, locale)],
    ...(trial ? [[t("sub.trialEnd"), fmtDay(b.plan.trial_ends_at, locale)] as [string, string]] : [
      [t("sub.period"), period] as [string, string],
      ...(s.ends_at ? [] : [[t("sub.renewal"), s.renews_at ? fmtDay(s.renews_at, locale) : t("sub.notSet")] as [string, string]])]),
    ...(s.ends_at ? [[t("sub.endsOn"), fmtDay(s.ends_at, locale)] as [string, string]] : []),
    [t("sub.amount"), s.amount_minor === null ? t("sub.notSet") : `${fmtMoney(s.amount_minor, s.currency, locale)} ${t("bill.exVat")}`,
      s.amount_source === "plan" ? t("sub.planPrice") : undefined],
    [t("sub.frequency"), s.billing_interval ? t(s.billing_interval === "year" ? "bill.yearly" : "bill.monthly") : t("sub.notSet")],
  ];
  const keep = b.plan.limits.max_retention_days;
  return (
    <Card title={t("sub.title")}>
      <p className="mb-4 flex flex-wrap items-center gap-2">
        <span className="font-display text-xl font-semibold">{b.plan.name}</span>
        <Badge tone={statusTone(b.plan.status)}>{t(`bill.st.${b.plan.status}` as MessageKey)}</Badge>
      </p>
      <dl className="grid gap-4 text-sm sm:grid-cols-2 lg:grid-cols-3">
        {facts.map(([k, v, note]) => (
          <div key={k}><dt className="text-xs text-ink-mute">{k}</dt><dd className="mt-0.5 font-medium">{v}</dd>
            {note && <dd className="text-xs text-ink-mute">{note}</dd>}</div>
        ))}
      </dl>
      <h3 className="mb-3 mt-6 text-sm font-semibold">{t("sub.included")}</h3>
      <ul className="grid gap-x-8 gap-y-3 md:grid-cols-2">
        {USAGE_ROWS.map((k) => (
          <UsageBar key={k} label={t(`plan.${k}` as MessageKey)} used={b.usage[k] ?? 0} limit={b.plan.limits[k]} />
        ))}
        {keep && <li className="flex justify-between gap-3 text-sm"><span>{t("plan.max_retention_days")}</span><span className="tabular-nums text-ink-soft">{keep}</span></li>}
      </ul>
      <p className="mt-4 text-xs text-ink-mute">{t("sub.monthly")}</p>
    </Card>
  );
}

function TermsCard({ b, canManage, onModify }: { b: BillingOverview; canManage: boolean; onModify: () => void }) {
  const { t, locale, fmtDate } = useI18n();
  const qc = useQueryClient();
  const [stopping, setStopping] = useState(false);
  const refresh = () => qc.invalidateQueries({ queryKey: ["billing"] });
  const withdraw = useMutation({ mutationFn: () => api.del("/billing/plan-request"), onSuccess: refresh });
  const s = b.subscription;
  const asked = b.pending_request?.kind === "cancel" ? b.pending_request : null;
  const canStop = canManage && b.plan.active && !s.ends_at && !asked;
  return (
    <Card title={t("sub.terms")}>
      {s.terms && <p className="mb-4 whitespace-pre-line text-sm" dir="auto">{s.terms}</p>}
      {asked && (
        <div role="status" className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded border border-signal-warn/30 bg-signal-warn/10 px-3 py-2 text-sm">
          <span>{t("sub.stopPending", { date: fmtDate(asked.created_at) })}</span>
          {canManage && <button className="font-medium underline" disabled={withdraw.isPending} onClick={() => withdraw.mutate()}>{t("bill.cancelRequest")}</button>}
        </div>
      )}
      {s.ends_at && b.plan.active && <p role="status" className="mb-4 text-sm">{t("sub.stopsOn", { date: fmtDay(s.ends_at, locale) })}</p>}
      {stopping && canStop ? <StopForm onClose={() => setStopping(false)} onDone={refresh} /> : (
        <div className="flex flex-wrap gap-3">
          <Button onClick={onModify}>{t("sub.modify")}</Button>
          {canStop && <Button variant="ghost" onClick={() => setStopping(true)}>{t("sub.stop")}</Button>}
        </div>
      )}
      <ErrorBanner error={withdraw.error} />
    </Card>
  );
}

function StopForm({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const { t } = useI18n();
  const [reason, setReason] = useState("");
  const [message, setMessage] = useState("");
  const stop = useMutation({
    mutationFn: () => api.post("/billing/cancel-request", { reason, message }),
    onSuccess: () => { onDone(); onClose(); },
  });
  return (
    <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); if (reason) stop.mutate(); }}>
      <fieldset disabled={stop.isPending}>
        <legend className="mb-2 text-sm font-semibold">{t("sub.stopWhy")}</legend>
        <div className="grid gap-1 sm:grid-cols-2">
          {CANCEL_REASONS.map((r) => (
            <label key={r} className="flex items-center gap-2 py-1.5 text-sm">
              <input type="radio" name="stop-reason" required value={r} checked={reason === r} onChange={() => setReason(r)} />
              {t(`sub.why.${r}`)}
            </label>
          ))}
        </div>
      </fieldset>
      <label className="block"><span className="label">{t("sub.stopMessage")}</span>
        <textarea className="field" rows={3} maxLength={1000} value={message} onChange={(e) => setMessage(e.target.value)} /></label>
      <p className="text-sm text-ink-soft">{t("sub.stopInfo")}</p>
      <ErrorBanner error={stop.error} />
      <div className="flex flex-wrap gap-3">
        <Button type="submit" variant="danger" disabled={!reason || stop.isPending}>{t("sub.stop")}</Button>
        <Button type="button" variant="ghost" onClick={onClose}>{t("sub.keep")}</Button>
      </div>
    </form>
  );
}

function PlanCard({ p, current, pending, canManage, onRequest }: {
  p: PublicPlan; current: boolean; pending: boolean; canManage: boolean;
  onRequest: (key: string, interval: "month" | "year") => void;
}) {
  const { t, locale, fmtNum } = useI18n();
  const [interval, setInterval] = useState<"month" | "year">("month");
  const highlights = ["max_brands", "max_reports_per_month", "max_members"] as const;
  return (
    <div className={`flex flex-col rounded border p-4 ${current ? "border-brand bg-brand-tint/40" : "border-line"}`}>
      <div className="flex items-center justify-between gap-2">
        <h3 className="font-semibold">{p.name}</h3>
        {current && <Badge tone="brand">{t("bill.yourPlan")}</Badge>}
      </div>
      {p.description && <p className="mt-1 text-sm text-ink-soft">{p.description}</p>}
      <div className="mt-3 space-y-0.5 text-sm">
        {p.prices.length === 0 ? <p className="text-ink-mute">{t("bill.priceOnRequest")}</p> : p.prices.map((x) => (
          <p key={`${x.currency}-${x.billing_interval}`} className="tabular-nums">
            <span className="font-medium">{fmtMoney(x.amount_minor, x.currency, locale)}</span>
            <span className="text-ink-mute"> {t(`bill.per.${x.billing_interval}`)} {t("bill.exVat")}</span>
          </p>
        ))}
      </div>
      {!p.limits && <p className="mt-3 flex-1 text-xs text-ink-soft">{t("sub.offerDetails")}</p>}
      {p.limits && <ul className="mt-3 flex-1 space-y-1 text-xs text-ink-soft">
        {highlights.map((k) => (
          <li key={k} className="flex justify-between gap-2">
            <span>{t(`plan.${k}` as MessageKey)}</span>
            <span className="tabular-nums">{p.limits![k] === null || p.limits![k] === undefined ? t("plan.unlimited") : fmtNum(p.limits![k]!)}</span>
          </li>
        ))}
      </ul>}
      {canManage && !current && (
        <div className="mt-4 flex gap-2">
          <select className="field !w-auto" value={interval} aria-label={t("bill.interval")}
                  onChange={(e) => setInterval(e.target.value as "month" | "year")}>
            <option value="month">{t("bill.monthly")}</option>
            <option value="year">{t("bill.yearly")}</option>
          </select>
          <Button variant="ghost" disabled={pending} onClick={() => onRequest(p.key, interval)}>{t("bill.request")}</Button>
        </div>
      )}
    </div>
  );
}

function PlansCard({ b, canManage, open, onToggle }: {
  b: BillingOverview; canManage: boolean; open: boolean; onToggle: () => void;
}) {
  const { t, fmtDate } = useI18n();
  const qc = useQueryClient();
  const refresh = () => qc.invalidateQueries({ queryKey: ["billing"] });
  const request = useMutation({
    mutationFn: (v: { plan_key: string; billing_interval: string }) => api.post("/billing/plan-request", v),
    onSuccess: refresh,
  });
  const cancel = useMutation({ mutationFn: () => api.del("/billing/plan-request"), onSuccess: refresh });
  const pendingPlan = b.plans.find((p) => p.key === b.pending_request?.plan_key);
  return (
    <Card title={t("bill.plans")}>
      <Button variant={open ? "ghost" : undefined} aria-expanded={open} aria-controls="offers" onClick={onToggle}>
        {t(open ? "sub.hideOffers" : "sub.showOffers")}
      </Button>
      <div id="offers" hidden={!open} className="mt-4">
      {!canManage && <p className="mb-4 text-sm text-ink-soft">{t("bill.askAdmin")}</p>}
      {b.pending_request?.kind === "change" && (
        <div role="status" className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded border border-signal-warn/30 bg-signal-warn/10 px-3 py-2 text-sm">
          <span>{t("bill.pending", { plan: pendingPlan?.name ?? b.pending_request.plan_key, date: fmtDate(b.pending_request.created_at) })}</span>
          {canManage && <button className="font-medium underline" disabled={cancel.isPending} onClick={() => cancel.mutate()}>{t("bill.cancelRequest")}</button>}
        </div>
      )}
      <ErrorBanner error={request.error ?? cancel.error} />
      {b.plans.length === 0 ? (
        <p className="text-sm text-ink-mute">{t("bill.noPlans")}</p>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {b.plans.map((p) => (
            <PlanCard key={p.key} p={p} current={p.key === b.plan.key} canManage={canManage}
                      pending={!!b.pending_request || request.isPending}
                      onRequest={(plan_key, billing_interval) => request.mutate({ plan_key, billing_interval })} />
          ))}
        </div>
      )}
      </div>
    </Card>
  );
}

function AccountCard({ b, canManage }: { b: BillingOverview; canManage: boolean }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const [form, setForm] = useState<BillingAccount>(b.account);
  useEffect(() => setForm(b.account), [b.account]);
  const save = useMutation({
    mutationFn: () => api.put("/billing/account", form),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["billing"] }),
  });
  const errs = fieldErrors(save.error);
  return (
    <Card title={t("bill.account")}>
      <p className="mb-3 text-sm text-ink-soft">{t("bill.accountHelp")}</p>
      {b.missing_fields.length > 0 && (
        <p role="status" className="mb-4 rounded border border-signal-warn/30 bg-signal-warn/10 px-3 py-2 text-sm text-signal-warn">
          {t("bill.missing", { fields: b.missing_fields.map((f) => t(`bill.f.${f}` as MessageKey)).join(", ") })}
        </p>
      )}
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <fieldset disabled={!canManage || save.isPending} className="grid gap-4 sm:grid-cols-2">
          {ACCOUNT_FIELDS.map((f) => (
            <Field key={f} label={t(`bill.f.${f}` as MessageKey)} value={form[f] ?? ""} error={errs[f]}
                   dir={["rc", "nif", "nis", "article_imposition", "vat_number", "email", "phone"].includes(f) ? "ltr" : undefined}
                   onChange={(e) => setForm({ ...form, [f]: e.target.value })} />
          ))}
          <label className="block"><span className="label">{t("bill.f.currency")}</span>
            <select className="field" value={form.currency} onChange={(e) => setForm({ ...form, currency: e.target.value })}>
              {["DZD", "EUR", "USD"].map((c) => <option key={c}>{c}</option>)}
            </select>
          </label>
        </fieldset>
        <ErrorBanner error={save.error && Object.keys(errs).length === 0 ? save.error : null} />
        {canManage && (
          <div className="flex items-center gap-3">
            <Button type="submit" disabled={save.isPending}>{t("common.save")}</Button>
            {save.isSuccess && <span className="text-sm text-brand">{t("common.saved")}</span>}
          </div>
        )}
      </form>
    </Card>
  );
}

function InvoicesCard({ b }: { b: BillingOverview }) {
  const { t, locale } = useI18n();
  const due = amountDue(b.invoices);
  return (
    <Card title={t("bill.invoices")}>
      {due.length > 0 && (
        <p role="status" className="mb-4 text-sm">{t("sub.due")} <span className="font-semibold tabular-nums">{due.map((d) => fmtMoney(d.minor, d.currency, locale)).join(" + ")}</span></p>
      )}
      {b.invoices.length === 0 ? <p className="text-sm text-ink-mute">{t("bill.noInvoices")}</p> : (
        <>
        {/* Phone: one block per invoice, so that amount, status and PDF stay on screen. */}
        <ul className="-my-2 divide-y divide-line text-sm sm:hidden">
          {b.invoices.map((i) => (
            <li key={i.id} className="space-y-1 py-3">
              <p className="flex items-center justify-between gap-3"><span className="font-mono text-xs"><bdi dir="ltr">{i.number}</bdi></span><Badge tone={clientInvoiceTone(i.status)}>{t(`sub.inv.${i.status}`)}</Badge></p>
              <p className="flex items-center justify-between gap-3"><span className="font-medium tabular-nums">{fmtMoney(i.total_minor, i.currency, locale)}</span>
                <a className="px-2 py-1 text-brand hover:underline" href={`/api/v1/billing/invoices/${i.id}/pdf`} aria-label={`PDF ${i.number}`}>PDF</a></p>
              <p className="text-xs text-ink-mute">{fmtDay(i.issue_date, locale)} · {t("bill.col.due")} : {fmtDay(i.due_date, locale)}</p>
            </li>
          ))}
        </ul>
        <div className="-mx-5 hidden overflow-x-auto sm:block">
          <table className="w-full text-sm">
            <thead className="text-start text-xs text-ink-mute">
              <tr className="border-b border-line">
                {["number", "date", "due", "total", "status"].map((h) => <th key={h} className="px-5 py-2 text-start font-medium">{t(`bill.col.${h}` as MessageKey)}</th>)}
                <th />
              </tr>
            </thead>
            <tbody>
              {b.invoices.map((i) => (
                <tr key={i.id} className="border-b border-line last:border-0">
                  <td className="whitespace-nowrap px-5 py-2 font-mono text-xs" dir="ltr">{i.number}</td>
                  <td className="whitespace-nowrap px-5 py-2">{fmtDay(i.issue_date, locale)}</td>
                  <td className="whitespace-nowrap px-5 py-2">{fmtDay(i.due_date, locale)}</td>
                  <td className="whitespace-nowrap px-5 py-2 tabular-nums">{fmtMoney(i.total_minor, i.currency, locale)}</td>
                  <td className="whitespace-nowrap px-5 py-2"><Badge tone={clientInvoiceTone(i.status)}>{t(`sub.inv.${i.status}`)}</Badge></td>
                  <td className="px-5 py-2 text-end">
                    <a className="text-brand hover:underline" href={`/api/v1/billing/invoices/${i.id}/pdf`} aria-label={`PDF ${i.number}`}>PDF</a>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        </>
      )}
    </Card>
  );
}

function PaymentsCard({ b }: { b: BillingOverview }) {
  const { t, locale } = useI18n();
  const paid = b.invoices.filter((i) => i.paid_at).sort((x, y) => y.paid_at!.localeCompare(x.paid_at!));
  if (paid.length === 0) return null;                    // no payment recorded: nothing to show
  return (
    <Card title={t("sub.payments")}>
      <ul className="-my-2 divide-y divide-line text-sm">
        {paid.map((i) => (
          <li key={i.id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 py-2">
            <span className="flex flex-wrap gap-x-3"><bdi>{fmtDay(i.paid_at, locale)}</bdi><bdi>{t(`adm.pm.${i.payment_method ?? "other"}` as MessageKey)}</bdi>{i.payment_reference && <bdi className="text-ink-mute">{i.payment_reference}</bdi>}</span>
            <span className="tabular-nums"><span className="font-mono text-xs text-ink-mute" dir="ltr">{i.number}</span> <span className="ms-2 font-medium">{fmtMoney(i.total_minor, i.currency, locale)}</span></span>
          </li>
        ))}
      </ul>
    </Card>
  );
}

export default function BillingPage() {
  const { t } = useI18n();
  const canManage = useCan("billing:manage");
  const q = useQuery({ queryKey: ["billing"], queryFn: () => api.get<BillingOverview>("/billing") });
  const [offers, setOffers] = useState(false);
  const plansRef = useRef<HTMLDivElement>(null);
  const loaded = !!q.data;
  // Links to "/subscription#plans" (plan limit reached) open the offers, from this page too.
  useEffect(() => {
    if (!loaded) return;
    const sync = () => {
      if (window.location.hash !== "#plans") return;
      setOffers(true);
      requestAnimationFrame(() => plansRef.current?.scrollIntoView({ block: "start" }));
    };
    sync();
    window.addEventListener("hashchange", sync);
    return () => window.removeEventListener("hashchange", sync);
  }, [loaded]);
  if (q.error) return <ErrorBanner error={q.error} />;
  if (!q.data) return <Spinner />;
  const b = q.data;
  const modify = () => {
    setOffers(true);
    requestAnimationFrame(() => plansRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }));
  };
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold">{t("bill.title")}</h1>
        <p className="mt-1 text-sm text-ink-soft">{t("bill.subtitle")}</p>
      </div>
      {!b.plan.active && (
        <div role="alert" className="rounded border border-signal-neg/30 bg-signal-neg/5 px-4 py-3 text-sm text-signal-neg">
          {t("bill.inactive")}
        </div>
      )}
      <ContractCard b={b} />
      <InvoicesCard b={b} />
      <PaymentsCard b={b} />
      <TermsCard b={b} canManage={canManage} onModify={modify} />
      <div id="plans" ref={plansRef} className="scroll-mt-6">
        <PlansCard b={b} canManage={canManage} open={offers} onToggle={() => setOffers(!offers)} />
      </div>
      <AccountCard b={b} canManage={canManage} />
    </div>
  );
}
