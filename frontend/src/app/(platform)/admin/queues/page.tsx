"use client";

import { useQuery } from "@tanstack/react-query";
import { PageHead } from "@/components/admin/page-head";
import { useI18n } from "@/components/providers";
import { Card, ErrorBanner, Spinner } from "@/components/ui";
import { api, type JobQueues } from "@/lib/api";

/** Background jobs, read only: what waits, what runs, what failed. No job content is sent. */
export default function QueuesPage() {
  const { t, fmtDate, fmtNum } = useI18n();
  const q = useQuery({ queryKey: ["admin", "jobs"], queryFn: () => api.get<JobQueues>("/admin/jobs"), refetchInterval: 15_000 });
  const d = q.data;
  const sum = (k: "running" | "succeeded_24h" | "dead_7d") => (d?.kinds ?? []).reduce((n, x) => n + x[k], 0);
  const late = d ? Math.round(d.oldest_due_seconds / 60) : 0;
  return (
    <div className="space-y-6">
      <PageHead title="nav.a.queues" help="queues.help" />
      <ErrorBanner error={q.error} />
      {!d ? !q.error && <Spinner /> : <>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          {[[t("queues.due"), d.due], [t("queues.running"), sum("running")],
            [t("queues.done"), sum("succeeded_24h")], [t("queues.dead"), sum("dead_7d")]].map(([k, v]) => (
            <div key={k} className="card p-4">
              <p className="text-xs text-ink-mute">{k}</p>
              <p className="mt-1 text-lg font-semibold tabular-nums">{fmtNum(Number(v))}</p>
            </div>
          ))}
        </div>
        {late >= 5 && <p role="status" className="rounded border border-signal-warn/40 bg-signal-warn/10 px-3 py-2 text-sm">{t("queues.late", { n: late })}</p>}
        <Card title={t("queues.byKind")}>
          <div className="-mx-5 -my-5 overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-xs text-ink-mute"><tr className="border-b border-line">
                {["kind", "pending", "running", "done", "dead", "last"].map((h, i) =>
                  <th key={h} className={`px-4 py-2 font-medium ${i ? "text-end" : "text-start"}`}>{t(`queues.${h}` as "queues.kind")}</th>)}
              </tr></thead>
              <tbody className="divide-y divide-line">
                {d.kinds.map((k) => (
                  <tr key={k.kind}>
                    <td className="px-4 py-2"><code className="font-mono text-xs" dir="ltr">{k.kind}</code></td>
                    <td className="px-4 py-2 text-end tabular-nums">{k.pending}</td>
                    <td className="px-4 py-2 text-end tabular-nums">{k.running}</td>
                    <td className="px-4 py-2 text-end tabular-nums">{k.succeeded_24h}</td>
                    <td className={`px-4 py-2 text-end tabular-nums ${k.dead_7d ? "font-semibold text-signal-neg" : ""}`}>{k.dead_7d}</td>
                    <td className="whitespace-nowrap px-4 py-2 text-end text-xs text-ink-mute">{k.last_success_at ? fmtDate(k.last_success_at) : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
        <Card title={t("queues.failures")}>
          {d.failures.length === 0 ? <p className="text-sm text-ink-mute">{t("queues.noFailures")}</p> : (
            <ul className="-my-2 divide-y divide-line text-sm">
              {d.failures.map((f) => (
                <li key={f.id} className="space-y-1 py-2">
                  <p className="flex flex-wrap items-center gap-x-3 gap-y-1">
                    <code className="font-mono text-xs" dir="ltr">{f.kind}</code>
                    <span dir="auto">{f.tenant_name ?? t("queues.platform")}</span>
                    <span className="ms-auto text-xs text-ink-mute">{fmtDate(f.finished_at)} · {t("queues.attempts", { n: f.attempts })}</span>
                  </p>
                  {f.error && <p className="break-words font-mono text-xs text-ink-soft" dir="ltr">{f.error}</p>}
                </li>
              ))}
            </ul>
          )}
        </Card>
      </>}
    </div>
  );
}
