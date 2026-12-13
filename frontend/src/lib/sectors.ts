// Searching the operator's reference list of sectors (components/catalog SectorPicker).
import type { CatalogGroup, CatalogSector } from "./api";

/** Lower case, no accents, Arabic letter variants merged (أ إ آ → ا, ة → ه, ى → ي). */
export function fold(s: string): string {
  return s.normalize("NFD").replace(/[̀-ًͯ-ٰٟ]/g, "").toLowerCase()
    .replace(/[أإآ]/g, "ا").replace(/ة/g, "ه").replace(/ى/g, "ي")
    .replace(/[’'`-]/g, " ").replace(/\s+/g, " ").trim();
}

/** Every word typed must start a word of the sector's names (French, English or Arabic) or of
 * its group's: "hui" finds "Huiles alimentaires", "assur vie" finds "Assurance de personnes
 * (vie, santé…)", "poids" finds "Poids lourds et camions", "سيار" finds the automotive lines. */
export function filterSectors(groups: CatalogGroup[], query: string, hide: Set<string> = new Set()):
  { group: CatalogGroup; sectors: CatalogSector[] }[] {
  const words = fold(query).split(" ").filter(Boolean);
  const starts = (text: string, w: string) => fold(text).split(/[^\p{L}\p{N}]+/u).some((x) => x.startsWith(w));
  return groups
    .map((g) => ({
      group: g,
      sectors: g.sectors.filter((s) => !hide.has(s.id) && words.every((w) =>
        [s.name, s.name_en, s.name_ar, g.name, g.name_en, g.name_ar].some((n) => n && starts(n, w)))),
    }))
    .filter((x) => x.sectors.length > 0);
}
