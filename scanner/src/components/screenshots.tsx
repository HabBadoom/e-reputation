"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useI18n } from "@/components/providers";
import { Button } from "@/components/ui";
import {
  ACCEPTED_TYPES, ApiError, VIDEO_TYPES, api, isVideo, openLinkInBrowser, putVideoPart, uploadScreenshots, videos,
  type CollectionItem, type CollectionSession, type FileResult, type UploadResult, type VideoUpload,
} from "@/lib/api";
import { hasMessage, type MessageKey } from "@/lib/i18n";

type QueueState = "uploading" | "processing" | "added" | "duplicate" | "rejected" | "error";

interface Queued {
  key: string;            // name + size + lastModified: same file picked twice is skipped
  file: File;
  preview: string;        // local object URL, revoked when the entry leaves the queue
  state: QueueState;
  progress: number;
  code: string | null;
  video?: VideoUpload;    // screen recordings: the server's view of the upload and cutting
  elsewhere?: string;     // the same image is already in this other open collection
}

const fileKey = (f: File) => `${f.name}:${f.size}:${f.lastModified}`;
const RESUME = "scanner.video:";   // localStorage: file key → video id, to resume after a reload
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
const remember = (key: string, id: string | null) => {
  try {
    if (id) localStorage.setItem(RESUME + key, id);
    else localStorage.removeItem(RESUME + key);
  } catch { /* private mode: no resume after a reload, the rest works */ }
};
const recall = (key: string) => {
  try { return localStorage.getItem(RESUME + key); } catch { return null; }
};
const retriable = (e: unknown) =>
  !(e instanceof ApiError) || e.status === 0 || e.status === 429 || e.status >= 500;

/** Screenshot-first add zone: drag and drop, file picker, camera on phones. Each file uploads on
 *  its own (progress, retry); the zone stays ready for the next screenshot. */
export function ScreenshotDropzone({ session, disabled }: { session: CollectionSession; disabled?: boolean }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const picker = useRef<HTMLInputElement>(null);
  const camera = useRef<HTMLInputElement>(null);
  const [queue, setQueue] = useState<Queued[]>([]);
  const [dragging, setDragging] = useState(false);
  const [touch, setTouch] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => setTouch(window.matchMedia("(pointer: coarse)").matches), []);
  useEffect(() => () => queue.forEach((q) => URL.revokeObjectURL(q.preview)), []); // eslint-disable-line react-hooks/exhaustive-deps

  const update = (key: string, patch: Partial<Queued>) =>
    setQueue((qs) => qs.map((q) => (q.key === key ? { ...q, ...patch } : q)));

  const applyResult = (r: UploadResult) => {
    qc.setQueryData(["session", r.session.id], r.session);
    qc.setQueryData(["items", session.id], r.items);
    qc.invalidateQueries({ queryKey: ["sessions"] });
  };

  /** A screen recording: sent in parts (each retried, the whole resumable), then cut into
   *  screenshots by the server. Returns the number of images added to the collection. */
  const sendVideo = async (entry: Queued): Promise<number> => {
    const f = entry.file;
    update(entry.key, { state: "uploading", progress: 0, code: null });
    try {
      let v: VideoUpload | null = null;
      const saved = recall(entry.key);
      if (saved) {
        try {
          const old = await videos.get(saved);
          if (old.session_id === session.id && old.size_bytes === f.size && old.status !== "expired"
              && old.status !== "failed") v = old;
        } catch { /* forgotten by the server: start again */ }
      }
      if (!v) {
        v = await videos.start(session.id, f);
        remember(entry.key, v.id);
      }
      if (v.status === "uploading") {
        const part = v.part_bytes;
        const sizeOf = (n: number) => Math.min(part, f.size - (n - 1) * part);
        const done = new Set(v.parts_received);
        let sent = Array.from(done).reduce((a, n) => a + sizeOf(n), 0);
        for (let n = 1; n <= v.parts_total; n++) {
          if (done.has(n)) continue;
          const blob = f.slice((n - 1) * part, (n - 1) * part + sizeOf(n));
          for (let attempt = 0; ; attempt++) {
            try {
              await putVideoPart(v.id, n, blob, (p) => update(entry.key, { progress: (sent + p * blob.size) / f.size }));
              break;
            } catch (e) {
              if (!retriable(e) || attempt >= 4) throw e;
              await sleep(2000 * 2 ** attempt);      // 2, 4, 8, 16 s: a mobile connection coming back
            }
          }
          sent += blob.size;
          update(entry.key, { progress: sent / f.size });
        }
        v = await videos.complete(v.id);
      }
      update(entry.key, { state: "processing", progress: 1, video: v });
      let misses = 0;
      while (v.status === "queued" || v.status === "processing") {
        await sleep(3000);
        try {
          v = await videos.get(v.id);
          misses = 0;
          update(entry.key, { video: v });
        } catch (e) {
          if (!retriable(e) || ++misses > 20) throw e;
        }
      }
      remember(entry.key, null);
      qc.invalidateQueries({ queryKey: ["items", session.id] });
      qc.invalidateQueries({ queryKey: ["session", session.id] });
      qc.invalidateQueries({ queryKey: ["sessions", "open"] });
      if (v.status === "done" && v.frames_added > 0) {
        update(entry.key, { state: "added", video: v });
        return v.frames_added;
      }
      update(entry.key, { state: "rejected", code: v.error_code ?? "video_failed", video: v });
      return 0;
    } catch (e) {
      update(entry.key, { state: "error", code: e instanceof ApiError ? e.code : "network_error" });
      return 0;
    }
  };

  const send = async (entry: Queued) => {
    if (isVideo(entry.file)) return (await sendVideo(entry)) > 0;
    update(entry.key, { state: "uploading", progress: 0, code: null });
    try {
      const r = await uploadScreenshots(session.id, [entry.file], (p) => update(entry.key, { progress: p }));
      const res: FileResult | undefined = r.results[0];
      applyResult(r);
      update(entry.key, { state: res?.status ?? "error", code: res?.code ?? null, progress: 1,
                          elsewhere: res?.elsewhere_session_id ?? undefined });
      // Already in another open collection: the tile stays, with the warning, until dismissed.
      if (res?.status === "added" && !res.elsewhere_session_id) {
        // Confirm, then clear the tile: the screenshot now shows in the collection below.
        setTimeout(() => {
          URL.revokeObjectURL(entry.preview);
          setQueue((qs) => qs.filter((q) => q.key !== entry.key));
        }, 1500);
      }
      return res?.status === "added";
    } catch (e) {
      update(entry.key, { state: "error", code: e instanceof ApiError ? e.code : "network_error" });
      return false;
    }
  };

  const addFiles = async (list: FileList | File[] | null) => {
    if (!list || disabled) return;
    const known = new Set(queue.map((q) => q.key));
    const fresh: Queued[] = [];
    for (const file of Array.from(list)) {
      const key = fileKey(file);
      if (known.has(key)) continue;
      known.add(key);
      const video = isVideo(file);
      const ok = video || ACCEPTED_TYPES.includes(file.type);
      fresh.push({ key, file, preview: ok && !video ? URL.createObjectURL(file) : "", state: ok ? "uploading" : "rejected",
                   progress: 0, code: ok ? null : "unsupported_type" });
    }
    if (!fresh.length) return;
    setNotice(null);
    setQueue((qs) => [...qs, ...fresh]);
    let added = 0;
    for (const entry of fresh.filter((f) => f.state === "uploading")) {
      // One at a time: honest progress, gentle on mobile data. A video counts its images.
      if (isVideo(entry.file)) added += await sendVideo(entry);
      else if (await send(entry)) added += 1;
    }
    if (added) setNotice(t(added === 1 ? "upload.addedOne" : "upload.addedMany", { n: added }));
  };

  const reason = (code: string | null) => {
    const key = `upload.err.${code ?? "unknown"}`;
    return hasMessage(key) ? t(key) : t("upload.err.unknown");
  };

  return (
    <section aria-labelledby="add-screenshot" className="space-y-3">
      <div
        onDragOver={(e) => { e.preventDefault(); if (!disabled) setDragging(true); }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => { e.preventDefault(); setDragging(false); void addFiles(e.dataTransfer.files); }}
        className={`rounded border-2 border-dashed px-6 py-10 text-center transition-colors ${
          dragging ? "border-brand bg-brand-tint" : "border-brand/40 bg-brand-tint/40"} ${disabled ? "opacity-60" : ""}`}
      >
        <h2 id="add-screenshot" className="text-lg font-semibold text-brand-strong">{t("collect.importScreenshot")}</h2>
        <p className="mx-auto mt-2 max-w-md text-sm text-ink-soft">{t("collect.screenshotKinds")}</p>
        <div className="mt-5 flex flex-wrap justify-center gap-2">
          <Button disabled={disabled} onClick={() => picker.current?.click()}>{t("upload.choose")}</Button>
          {touch && (
            <Button variant="ghost" disabled={disabled} onClick={() => camera.current?.click()}>{t("upload.camera")}</Button>
          )}
        </div>
        <p className="mt-3 text-xs text-ink-mute">{t("upload.hint")}</p>
        <input ref={picker} type="file" accept={[...ACCEPTED_TYPES, ...VIDEO_TYPES, ".mov", ".mp4", ".webm"].join(",")} multiple hidden
               onChange={(e) => { void addFiles(e.target.files); e.target.value = ""; }} />
        <input ref={camera} type="file" accept="image/*" capture="environment" hidden
               onChange={(e) => { void addFiles(e.target.files); e.target.value = ""; }} />
      </div>

      {notice && <p role="status" className="text-sm text-signal-pos">{notice}</p>}

      {queue.length > 0 && (
        <ul className="grid grid-cols-2 gap-3 sm:grid-cols-4" aria-live="polite">
          {queue.map((q) => (
            <li key={q.key} className="overflow-hidden rounded border border-line bg-paper-raised text-xs">
              {q.preview ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={q.preview} alt="" className="h-28 w-full object-cover object-top" />
              ) : isVideo(q.file) ? (
                <div className="flex h-28 flex-col items-center justify-center gap-1 bg-paper-sunk text-ink-mute">
                  <span className="text-2xl" aria-hidden>🎬</span>
                  <span>{t("upload.video.label")}</span>
                </div>
              ) : <div className="h-28 bg-paper-sunk" />}
              <div className="space-y-1 p-2">
                <p className="truncate" title={q.file.name}>{q.file.name}</p>
                {q.state === "uploading" && (
                  <div className="h-1.5 rounded bg-paper-sunk" role="progressbar" aria-valuemin={0} aria-valuemax={100}
                       aria-valuenow={Math.round(q.progress * 100)}>
                    <div className="h-1.5 rounded bg-brand" style={{ width: `${Math.round(q.progress * 100)}%` }} />
                  </div>
                )}
                {q.state === "uploading" && isVideo(q.file) && (
                  <p className="text-ink-mute">{t("upload.video.sending", { pct: Math.round(q.progress * 100) })}</p>
                )}
                {q.state === "processing" && <p className="text-ink-soft">{t("upload.video.cutting")}</p>}
                {q.state === "added" && !q.video && !q.elsewhere && <p className="text-signal-pos">{t("upload.added")}</p>}
                {q.state === "added" && q.elsewhere && (
                  <p className="text-signal-warn">
                    {t("upload.elsewhere")}{" "}
                    <a href={`/collect/${q.elsewhere}`} target="_blank" rel="noopener" className="underline">
                      {t("upload.elsewhereOpen")}
                    </a>
                  </p>
                )}
                {q.state === "added" && q.video && (
                  <p className="text-signal-pos">
                    {t(q.video.frames_added === 1 ? "upload.video.doneOne" : "upload.video.doneMany", { n: q.video.frames_added })}
                    {q.video.frames_truncated && <span className="block text-signal-warn">{t("upload.video.truncated")}</span>}
                  </p>
                )}
                {q.state === "duplicate" && <p className="text-signal-warn">{t("upload.duplicate")}</p>}
                {(q.state === "rejected" || q.state === "error") && <p className="text-signal-neg">{reason(q.code)}</p>}
                <div className="flex gap-2">
                  {q.state === "error" && (
                    <button className="text-brand hover:underline" onClick={() => void send(q)}>{t("upload.retry")}</button>
                  )}
                  {q.state !== "uploading" && (q.state !== "added" || q.video || q.elsewhere) && (
                    <button className="text-ink-mute hover:underline" onClick={() => {
                      URL.revokeObjectURL(q.preview);
                      setQueue((qs) => qs.filter((x) => x.key !== q.key));
                    }}>{t("upload.dismiss")}</button>
                  )}
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/** The collection's screenshots, in order: preview, move, remove. */
export function ItemsGrid({ session, items }: { session: CollectionSession; items: CollectionItem[] }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const reorder = useMutation({
    mutationFn: (ids: string[]) => api.put<CollectionItem[]>(`/sessions/${session.id}/items/order`, { item_ids: ids }),
    onSuccess: (r) => qc.setQueryData(["items", session.id], r),
  });
  const remove = useMutation({
    mutationFn: (id: string) => api.del<CollectionSession>(`/items/${id}`),
    onSuccess: (s) => {
      qc.setQueryData(["session", s.id], s);
      qc.invalidateQueries({ queryKey: ["items", session.id] });
    },
  });
  const move = (i: number, dir: -1 | 1) => {
    const ids = items.map((x) => x.id);
    [ids[i], ids[i + dir]] = [ids[i + dir], ids[i]];
    reorder.mutate(ids);
  };
  const byId = new Map(items.map((x, i) => [x.id, i + 1]));

  if (!items.length) return <p className="text-sm text-ink-mute">{t("items.empty")}</p>;
  return (
    <ol className="grid grid-cols-2 gap-3 sm:grid-cols-4">
      {items.map((it, i) => (
        <li key={it.id} className="overflow-hidden rounded border border-line bg-paper-raised text-xs">
          <div className="relative">
            {it.source_type === "url" && (
              <div className="flex h-36 flex-col justify-center gap-1 bg-brand/5 px-3">
                <span className="text-lg" aria-hidden>🔗</span>
                <span className="line-clamp-3 break-all text-[11px] text-ink-soft" dir="ltr" title={it.source_url ?? ""}>{it.source_url}</span>
              </div>
            )}
            {it.source_type === "screenshot" && !it.file && (
              <div className="flex h-36 items-center justify-center bg-paper-sunk px-3 text-center text-[11px] text-ink-mute">
                {t("items.imagePurged")}
              </div>
            )}
            {it.file && (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={it.file.url} alt={it.file.original_filename} loading="lazy"
                   className="h-36 w-full bg-paper-sunk object-cover object-top" />
            )}
            <span className="absolute start-1.5 top-1.5 rounded bg-black/75 px-1.5 py-0.5 text-white">{i + 1}</span>
          </div>
          <div className="space-y-1 p-2">
            {it.source_type === "url" ? (
              <>
                <p className="font-medium">{t("items.link")}{it.platform && it.platform !== "web" ? ` · ${it.platform}` : ""}</p>
                <p className={it.captures ? "text-signal-pos" : "text-ink-mute"}>
                  {it.captures ? t("items.linkCaptures", { n: it.captures }) : t("items.linkNoCapture")}
                </p>
                {session.is_open && (
                  <button className="font-medium text-brand hover:underline" onClick={() => openLinkInBrowser(it.id)}>
                    {t("items.openLink")}
                  </button>
                )}
              </>
            ) : (
              <>
                <p className="truncate" title={it.file?.original_filename}>{it.file?.original_filename || t("items.screenshot")}</p>
                <ItemStatus item={it} />
                {it.link_item_id && (
                  <p className="text-ink-mute">🔗 {t("items.fromLink", { n: byId.get(it.link_item_id) ?? "?" })}</p>
                )}
              </>
            )}
            {it.extraction?.status === "done" && (
              <Link href={`/collect/items/${it.id}?s=${session.id}&n=${i + 1}`}
                    className="inline-block font-medium text-brand hover:underline">
                {t("items.review")} · {t("items.entries", { n: it.extraction.entries })}
              </Link>
            )}
            {it.possible_duplicate_of && (
              <p className="text-signal-warn">{t("items.possibleDuplicate", { n: byId.get(it.possible_duplicate_of) ?? "?" })}</p>
            )}
            {session.is_open && (
              <div className="flex items-center gap-1">
                <button className="rounded px-1.5 py-0.5 hover:bg-paper-sunk disabled:opacity-30" aria-label={t("items.moveUp")}
                        disabled={i === 0 || reorder.isPending} onClick={() => move(i, -1)}>↑</button>
                <button className="rounded px-1.5 py-0.5 hover:bg-paper-sunk disabled:opacity-30" aria-label={t("items.moveDown")}
                        disabled={i === items.length - 1 || reorder.isPending} onClick={() => move(i, 1)}>↓</button>
                <button className="ms-auto text-ink-mute hover:text-signal-neg" disabled={remove.isPending}
                        onClick={() => { if (window.confirm(t("items.removeConfirm"))) remove.mutate(it.id); }}>
                  {t("items.remove")}
                </button>
              </div>
            )}
          </div>
        </li>
      ))}
    </ol>
  );
}

const STATUS_TONE: Record<CollectionItem["status"], string> = {
  pending: "text-ink-mute",
  processing: "text-signal-info",
  ready: "text-signal-pos",
  needs_review: "text-signal-warn",
  failed: "text-signal-neg",
};

export function ItemStatus({ item }: { item: CollectionItem }) {
  const { t } = useI18n();
  const err = item.status === "failed" && item.error_code ? `upload.err.${item.error_code}` : null;
  return (
    <p className={`flex items-center gap-1 ${STATUS_TONE[item.status]}`} role="status">
      {item.status === "processing" && (
        <span className="inline-block h-2 w-2 animate-pulse rounded-full bg-current" aria-hidden />
      )}
      {item.extraction?.validated_at ? `✓ ${t("itemStatus.validated")}` : t(`itemStatus.${item.status}` as MessageKey)}
      {err && hasMessage(err) && <span className="text-ink-mute">— {t(err as MessageKey)}</span>}
    </p>
  );
}
