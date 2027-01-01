// Word cloud layout (Talkwalker-like theme cloud): terms packed on an Archimedean spiral from
// the centre, largest first, no overlap; tone = net sentiment of the mentions using the term.

export interface CloudItem {
  key: string; label: string; count: number; positive: number; neutral: number; negative: number;
  previous?: number;   // "Tendances": mentions in the previous period
  share?: number; previousShare?: number;   // % of the mentions, now and then
  weight?: number;     // what the size follows (default: count; "Tendances": the increase)
}

export interface Placed { item: CloudItem; x: number; y: number; w: number; h: number; size: number; tone: Tone }
export type Tone = "positive" | "neutral" | "negative";

const MIN_FONT = 13;
const MAX_FONT = 50;

/** Net tone of the mentions using the term: clearly positive, clearly negative, or neutral. */
export function toneOf(i: CloudItem): Tone {
  const analysed = i.positive + i.neutral + i.negative;
  if (!analysed) return "neutral";
  const net = (i.positive - i.negative) / analysed;
  return net >= 0.2 ? "positive" : net <= -0.2 ? "negative" : "neutral";
}

export function layoutCloud(items: CloudItem[], width: number, height: number,
                            measure: (text: string, size: number) => number): Placed[] {
  const wt = (i: CloudItem) => i.weight ?? i.count;
  const sorted = [...items].filter((i) => wt(i) > 0).sort((a, b) => wt(b) - wt(a));
  if (!sorted.length || width < 50) return [];
  const max = wt(sorted[0]), min = wt(sorted[sorted.length - 1]);
  const placed: Placed[] = [];
  const ratio = width / height;
  const hits = (x: number, y: number, w: number, h: number) =>
    x < 2 || y < 2 || x + w > width - 2 || y + h > height - 2
    || placed.some((p) => x < p.x + p.w && x + w > p.x && y < p.y + p.h && y + h > p.y);
  for (const item of sorted) {
    const t = max === min ? 1 : Math.sqrt((wt(item) - min) / (max - min));
    let size = Math.round(MIN_FONT + (MAX_FONT - MIN_FONT) * t);
    let spot: { x: number; y: number; w: number; h: number } | null = null;
    while (!spot && size >= MIN_FONT - 2) {
      const w = measure(item.label, size) + size * 0.45;    // a little air around each word
      const h = size * 1.12;
      for (let s = 0; s < 2600; s += 1) {
        const a = s * 0.21;
        const r = 1.6 * a;
        const x = width / 2 + r * Math.cos(a) * ratio * 0.62 - w / 2;
        const y = height / 2 + r * Math.sin(a) * 0.62 - h / 2;
        if (!hits(x, y, w, h)) { spot = { x, y, w, h }; break; }
        if (r * 0.62 > Math.max(width, height)) break;
      }
      if (!spot) size -= 3;                                // try smaller before giving up
    }
    if (!spot) continue;
    placed.push({ item, ...spot, size, tone: toneOf(item) });
  }
  return placed;
}
