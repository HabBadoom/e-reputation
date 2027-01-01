"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useI18n } from "@/components/providers";
import { Badge, Button, ErrorBanner, Spinner } from "@/components/ui";
import { api, type AiActionOut, type AiTask, type AiTaskDetail, type Page } from "@/lib/api";
import { useCan } from "@/lib/session";

// Replies to mentions, drafted by AI and approved by a person: a client feature, shown in
// Mentions. Agents, tools and timings stay in the platform's "AI agents" page.

const REPLY = "use_response";
const RUNNING = ["queued", "running"];

/** One draft: edit, approve or reject; the approved text to copy. */
export function ResponseDraft({ a, canApprove }: { a: AiActionOut; canApprove: boolean }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const [reply, setReply] = useState(String(a.params.reply ?? ""));
  const refresh = () => { qc.invalidateQueries({ queryKey: ["ai-task"] }); qc.invalidateQueries({ queryKey: ["ai-approvals"] }); qc.invalidateQueries({ queryKey: ["ai-tasks"] }); };
  const approve = useMutation({
    mutationFn: () => api.post(`/ai/actions/${a.id}/approve`, reply !== a.params.reply ? { reply } : {}),
    onSuccess: refresh,
  });
  const reject = useMutation({ mutationFn: () => api.post(`/ai/actions/${a.id}/reject`, {}), onSuccess: refresh });
  const url = typeof a.rationale.mention_url === "string" ? a.rationale.mention_url : null;
  return (
    <div className="space-y-2">
      {url && (
        <p className="text-xs text-ink-soft">
          {t("ai.replyTo")} <a href={url} target="_blank" rel="noopener noreferrer nofollow" className="text-brand hover:underline" dir="auto">
            {String(a.rationale.mention_title || url)}</a>
        </p>
      )}
      {a.status === "pending_approval" && canApprove ? (
        <>
          <textarea className="field min-h-24" dir="auto" maxLength={800} aria-label={t("replies.title")} value={reply} onChange={(e) => setReply(e.target.value)} />
          {Boolean(a.params.needs_facts) && <p className="text-xs text-signal-warn">{t("ai.needsFacts")}</p>}
          <div className="flex gap-2">
            <Button disabled={approve.isPending || !reply.trim()} onClick={() => approve.mutate()}>{t("ai.approveReply")}</Button>
            <Button variant="ghost" disabled={reject.isPending} onClick={() => reject.mutate()}>{t("ai.reject")}</Button>
          </div>
          <ErrorBanner error={approve.error ?? reject.error} />
        </>
      ) : (
        <p className="whitespace-pre-wrap rounded bg-paper-sunk p-3 text-sm" dir="auto">
          {String((a.result.approved_reply as string | undefined) ?? a.params.reply ?? "")}
        </p>
      )}
      {a.status === "executed" && <p className="text-xs text-ink-mute">{t("ai.notPublished")}</p>}
    </div>
  );
}

/** Drafts of one request, refreshed while they are being written. */
export function ReplyPanel({ taskId }: { taskId: string }) {
  const { t, fmtDate } = useI18n();
  const canApprove = useCan("ai:approve");
  const q = useQuery({
    queryKey: ["ai-task", taskId],
    queryFn: () => api.get<AiTaskDetail>(`/ai/tasks/${taskId}`),
    refetchInterval: (query) => (!query.state.data || RUNNING.includes(query.state.data.status) ? 2000 : false),
  });
  const qc = useQueryClient();
  const status = q.data?.status;
  useEffect(() => {                     // a finished draft joins the "to approve" list
    if (status === "waiting_approval") void qc.invalidateQueries({ queryKey: ["ai-approvals"] });
  }, [status, qc]);
  if (q.error) return <ErrorBanner error={q.error} />;
  if (!q.data) return <Spinner />;
  const drafts = q.data.actions.filter((a) => a.kind === REPLY);
  const running = RUNNING.includes(q.data.status);
  return (
    <div className="mt-3 space-y-4 rounded bg-paper-sunk p-3 text-sm" aria-live="polite">
      {running && <p className="text-ink-soft">{t("replies.writing")}</p>}
      {!running && drafts.length === 0 && <p className="text-signal-warn">{t("replies.noDraft")}</p>}
      {drafts.map((a) => (
        <div key={a.id} className="space-y-2">
          <p className="flex flex-wrap items-center gap-2">
            <strong>{t("replies.draft")}</strong>
            <Badge tone={a.status === "pending_approval" ? "warn" : a.status === "executed" ? "brand" : "neutral"}>{t(`ai.ast.${a.status}`)}</Badge>
            {a.approval?.status === "pending" && <span className="text-xs text-ink-mute">{t("ai.expires", { d: fmtDate(a.approval.expires_at) })}</span>}
          </p>
          <ResponseDraft a={a} canApprove={canApprove} />
          {a.status === "pending_approval" && !canApprove && <p className="text-xs text-ink-mute">{t("replies.askApprover")}</p>}
        </div>
      ))}
    </div>
  );
}

export function usePendingReplies() {
  const enabled = useCan("ai:read");
  return useQuery({
    queryKey: ["ai-approvals"], queryFn: () => api.get<AiActionOut[]>("/ai/approvals"),
    enabled, refetchInterval: 60_000, select: (all) => all.filter((a) => a.kind === REPLY),
  });
}

/** Mentions → Replies: what waits for approval, then the previous requests. */
export function RepliesView() {
  const { t, fmtDate } = useI18n();
  const canApprove = useCan("ai:approve");
  const pending = usePendingReplies();
  const tasks = useQuery({
    queryKey: ["ai-tasks", "replies"], queryFn: () => api.get<Page<AiTask>>("/ai/tasks?limit=100"),
    select: (p) => p.items.filter((x) => ["respond_to_mention", "crisis_response"].includes(x.resolved_kind ?? x.kind)),
  });
  const [open, setOpen] = useState<string | null>(null);
  return (
    <div className="space-y-6">
      <h1 className="sr-only">{t("replies.title")}</h1>
      <p className="text-sm text-ink-soft">{t("replies.help")}</p>
      <ErrorBanner error={pending.error ?? tasks.error} />
      <section className="space-y-2">
        <h2 className="text-lg font-semibold">{t("replies.pending")}</h2>
        {pending.isLoading ? <Spinner /> : pending.data?.length === 0 ? (
          <p className="rounded border border-dashed border-line p-6 text-center text-sm text-ink-mute">{t("replies.nonePending")}</p>
        ) : (
          <ul className="card divide-y divide-line">
            {pending.data?.map((a) => <li key={a.id} className="p-4 text-sm"><ResponseDraft a={a} canApprove={canApprove} />
              {!canApprove && <p className="mt-2 text-xs text-ink-mute">{t("replies.askApprover")}</p>}</li>)}
          </ul>
        )}
      </section>
      <section className="space-y-2">
        <h2 className="text-lg font-semibold">{t("replies.history")}</h2>
        {tasks.isLoading ? <Spinner /> : tasks.data?.length === 0 ? <p className="text-sm text-ink-mute">{t("replies.noHistory")}</p> : (
          <ul className="card divide-y divide-line">
            {tasks.data?.map((x) => (
              <li key={x.id} className="p-4 text-sm">
                <button className="flex w-full flex-wrap items-center gap-2 text-start" aria-expanded={open === x.id}
                        onClick={() => setOpen(open === x.id ? null : x.id)}>
                  <span className="font-medium">{t("replies.request", { d: fmtDate(x.created_at) })}</span>
                  <Badge tone={x.status === "waiting_approval" ? "warn" : x.status === "completed" ? "brand" : "neutral"}>{t(`ai.st.${x.status}`)}</Badge>
                </button>
                {open === x.id && <ReplyPanel taskId={x.id} />}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
