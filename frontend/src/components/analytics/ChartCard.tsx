"use client";

// A chart in a card: title, methodology note ("?", keyboard accessible), and a menu with
// PNG download, raw data (sortable table + CSV) and full screen.
import { useEffect, useId, useRef, useState, type ReactNode, type RefObject } from "react";
import { useI18n } from "@/components/providers";
import { toCsv } from "@/lib/analytics/format";
import type { EChartHandle } from "./EChart";

export interface RawData {
  columns: string[];
  rows: (string | number | null)[][];
}

function download(name: string, href: string) {
  const a = document.createElement("a");
  a.href = href;
  a.download = name;
  a.click();
}

export function ChartCard({ title, info, chart, data, file, className = "", children }: {
  title: string;
  info?: string;
  chart?: RefObject<EChartHandle | null>;
  data?: RawData;
  file: string;                 // download file name, without extension
  className?: string;
  children: ReactNode;
}) {
  const { t } = useI18n();
  const infoId = useId();
  const [showInfo, setShowInfo] = useState(false);
  const [showData, setShowData] = useState(false);
  const [full, setFull] = useState(false);
  const [menu, setMenu] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!full && !menu) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") { setFull(false); setMenu(false); }
    };
    const onClick = (e: MouseEvent) => {
      if (menu && menuRef.current && !menuRef.current.contains(e.target as Node)) setMenu(false);
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", onClick);
    return () => { document.removeEventListener("keydown", onKey); document.removeEventListener("mousedown", onClick); };
  }, [full, menu]);

  const png = () => {
    const url = chart?.current?.toPng();
    if (url) download(`${file}.png`, url);
    setMenu(false);
  };
  const csv = () => {
    if (!data) return;
    const blob = new Blob([toCsv([data.columns, ...data.rows])], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    download(`${file}.csv`, url);
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  return (
    <>
      {full && <div className="fixed inset-0 z-40 bg-black/50" onClick={() => setFull(false)} aria-hidden />}
      <section className={`card flex flex-col ${full ? "fixed inset-4 z-50 overflow-auto" : ""} ${className}`}
               aria-label={title}>
        <header className="flex items-start justify-between gap-2 border-b border-line px-4 py-3">
          <div className="flex items-center gap-1.5">
            <h2 className="text-sm font-semibold">{title}</h2>
            {info && (
              <button type="button" aria-expanded={showInfo} aria-controls={infoId}
                      aria-label={t("an.methodology")} onClick={() => setShowInfo(!showInfo)}
                      className="no-print flex h-5 w-5 items-center justify-center rounded-full border border-line text-xs text-ink-mute hover:bg-paper-sunk">?</button>
            )}
          </div>
          <div className="no-print relative" ref={menuRef}>
            <button type="button" aria-haspopup="menu" aria-expanded={menu} aria-label={t("an.menu")}
                    onClick={() => setMenu(!menu)}
                    className="rounded px-2 py-0.5 text-ink-mute hover:bg-paper-sunk">⋯</button>
            {menu && (
              <div role="menu" className="absolute end-0 z-30 mt-1 w-52 rounded border border-line bg-paper-raised py-1 text-sm shadow-lg">
                {chart && <button role="menuitem" className="block w-full px-3 py-1.5 text-start hover:bg-paper-sunk" onClick={png}>{t("an.png")}</button>}
                {data && <button role="menuitem" className="block w-full px-3 py-1.5 text-start hover:bg-paper-sunk"
                                 onClick={() => { setShowData(!showData); setMenu(false); }}>{showData ? t("an.hideData") : t("an.showData")}</button>}
                <button role="menuitem" className="block w-full px-3 py-1.5 text-start hover:bg-paper-sunk"
                        onClick={() => { setFull(!full); setMenu(false); }}>{full ? t("an.exitFull") : t("an.full")}</button>
              </div>
            )}
          </div>
        </header>
        {info && showInfo && <p id={infoId} className="border-b border-line bg-paper-sunk px-4 py-2 text-xs text-ink-soft">{info}</p>}
        <div className="flex-1 p-4">{children}</div>
        {data && showData && <DataTable data={data} onCsv={csv} />}
      </section>
    </>
  );
}

function DataTable({ data, onCsv }: { data: RawData; onCsv: () => void }) {
  const { t } = useI18n();
  const [sort, setSort] = useState<{ col: number; asc: boolean } | null>(null);
  const rows = sort === null ? data.rows : [...data.rows].sort((a, b) => {
    const x = a[sort.col], y = b[sort.col];
    const r = typeof x === "number" && typeof y === "number" ? x - y : String(x ?? "").localeCompare(String(y ?? ""));
    return sort.asc ? r : -r;
  });
  return (
    <div className="border-t border-line px-4 py-3">
      <div className="mb-2 flex justify-end">
        <button type="button" className="text-xs text-brand hover:underline" onClick={onCsv}>{t("an.csv")}</button>
      </div>
      <div className="max-h-72 overflow-auto">
        <table className="w-full text-xs tabular-nums">
          <thead>
            <tr>
              {data.columns.map((c, i) => (
                <th key={c} scope="col" className="border-b border-line px-2 py-1 text-start font-medium"
                    aria-sort={sort?.col === i ? (sort.asc ? "ascending" : "descending") : "none"}>
                  <button type="button" onClick={() => setSort({ col: i, asc: sort?.col === i ? !sort.asc : false })}>{c}</button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i} className="odd:bg-paper-sunk/50">
                {r.map((v, j) => <td key={j} dir="auto" className="px-2 py-1">{v ?? "—"}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

/** Chart states other than "data": loading, empty, error (with retry), unavailable (reason). */
export function ChartState({ kind, height = 280, message, onRetry }: {
  kind: "loading" | "empty" | "error" | "unavailable";
  height?: number;
  message?: string;
  onRetry?: () => void;
}) {
  const { t } = useI18n();
  if (kind === "loading") {
    return <div style={{ height }} className="animate-pulse rounded bg-paper-sunk" aria-busy="true" aria-label={t("common.loading")} />;
  }
  return (
    <div style={{ height }} className="flex flex-col items-center justify-center gap-2 rounded border border-dashed border-line px-6 text-center text-sm text-ink-mute">
      <p>{message ?? (kind === "empty" ? t("an.empty") : kind === "error" ? t("an.error") : t("an.unavailable"))}</p>
      {kind === "error" && onRetry && (
        <button type="button" className="text-brand hover:underline" onClick={onRetry}>{t("an.retry")}</button>
      )}
    </div>
  );
}
