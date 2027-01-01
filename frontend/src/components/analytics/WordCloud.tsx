"use client";

// Word cloud in the manner of Talkwalker's theme cloud: the most used terms packed around the
// centre (largest in the middle), size = number of mentions using the term, colour = the
// sentiment of those mentions (green positive, grey neutral, red negative). Hover shows the
// figures, click opens the mentions. Laid out here (Archimedean spiral, no overlap): no extra
// library, the same picture on screen and in the PDF reports.
import { useEffect, useMemo, useRef, useState } from "react";
import { layoutCloud, type CloudItem, type Placed, type Tone } from "@/lib/analytics/cloud";

export type { CloudItem };

// Colours of the interface: readable on the background of each theme.
const colorOf = (tone: Tone) => `rgb(var(--c-${tone === "positive" ? "pos" : tone === "negative" ? "neg" : "ink-mute"}))`;

export function WordCloud({ items, total, height = 360, label, onPick, fmt, words }: {
  items: CloudItem[];
  total: number;                       // mentions of the period (for the share)
  height?: number;
  label: string;
  onPick: (item: CloudItem) => void;
  fmt: (v: number) => string;
  words: { mentions: string; share: string; positive: string; neutral: string; negative: string;
           previous: string; isNew: string };
}) {
  const box = useRef<HTMLDivElement | null>(null);
  const [width, setWidth] = useState(0);
  const [hover, setHover] = useState<Placed | null>(null);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setWidth(el.clientWidth));
    ro.observe(el);
    setWidth(el.clientWidth);
    return () => ro.disconnect();
  }, []);
  const placed = useMemo(() => {
    if (!width || typeof document === "undefined") return [];
    const ctx = document.createElement("canvas").getContext("2d");
    const family = box.current ? getComputedStyle(box.current).fontFamily : "sans-serif";
    const measure = (text: string, size: number) => {
      if (!ctx) return text.length * size * 0.6;
      ctx.font = `600 ${size}px ${family}`;
      return ctx.measureText(text).width;
    };
    return layoutCloud(items, width, height, measure);
  }, [items, width, height]);

  return (
    <div ref={box} className="relative w-full select-none" style={{ height }} role="list" aria-label={label}>
      {placed.map((p) => (
        <button key={p.item.key} type="button" role="listitem" dir="auto"
                aria-label={`${p.item.label} : ${fmt(p.item.count)} ${words.mentions}`}
                onClick={() => onPick(p.item)}
                onMouseEnter={() => setHover(p)} onMouseLeave={() => setHover(null)}
                onFocus={() => setHover(p)} onBlur={() => setHover(null)}
                className="absolute whitespace-nowrap rounded font-semibold leading-none transition-opacity hover:opacity-100 focus-visible:outline focus-visible:outline-2"
                style={{ left: p.x, top: p.y, width: p.w, height: p.h, fontSize: p.size, color: colorOf(p.tone),
                         opacity: hover && hover !== p ? 0.35 : 1 }}>
          {p.item.label}
        </button>
      ))}
      {hover && (
        <div className="pointer-events-none absolute z-10 min-w-44 rounded border border-line bg-paper-raised px-3 py-2 text-xs shadow-lg"
             style={{ left: Math.min(Math.max(4, hover.x), Math.max(4, width - 190)),
                      top: hover.y + hover.h + 6 > height - 90 ? Math.max(4, hover.y - 92) : hover.y + hover.h + 6 }}>
          <p className="mb-1 text-sm font-semibold" dir="auto">{hover.item.label}</p>
          <p>{fmt(hover.item.count)} {words.mentions}
             {total ? ` · ${words.share} ${(100 * hover.item.count / total).toFixed(1)} %` : ""}</p>
          {hover.item.previous !== undefined && (
            <p className="font-medium text-brand-strong">
              {hover.item.previous && hover.item.count <= hover.item.previous
                ? `▲ ${hover.item.share} % (${words.previous} ${hover.item.previousShare} %)`
                : hover.item.previous
                ? `▲ +${fmt(hover.item.count - hover.item.previous)} (${words.previous} ${fmt(hover.item.previous)})`
                : `▲ ${words.isNew}`}
            </p>
          )}
          <Split item={hover.item} words={words} fmt={fmt} />
        </div>
      )}
    </div>
  );
}

function Split({ item, words, fmt }: { item: CloudItem; words: { positive: string; neutral: string; negative: string }; fmt: (v: number) => string }) {
  const all = item.positive + item.neutral + item.negative;
  if (!all) return null;
  const parts: [Tone, number][] = [["positive", item.positive], ["neutral", item.neutral], ["negative", item.negative]];
  return (
    <>
      <div className="mt-1.5 flex h-1.5 w-full overflow-hidden rounded-full bg-paper-sunk">
        {parts.map(([k, v]) => v ? <span key={k} style={{ width: `${(100 * v) / all}%`, background: colorOf(k) }} /> : null)}
      </div>
      <p className="mt-1 text-ink-soft">
        {parts.map(([k, v]) => `${words[k]} ${fmt(v)}`).join(" · ")}
      </p>
    </>
  );
}

export function CloudLegend({ words }: { words: { positive: string; neutral: string; negative: string } }) {
  return (
    <div className="mt-2 flex flex-wrap justify-center gap-4 text-xs text-ink-soft">
      {(["positive", "neutral", "negative"] as Tone[]).map((k) => (
        <span key={k} className="inline-flex items-center gap-1.5">
          <span className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: colorOf(k) }} />{words[k]}
        </span>
      ))}
    </div>
  );
}
