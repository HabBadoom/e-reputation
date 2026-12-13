import { describe, expect, it } from "vitest";
import type { CatalogGroup } from "./api";
import { filterSectors, fold } from "./sectors";

const s = (id: string, name: string, name_en = "", name_ar = "") => ({ id, key: id, name, name_en, name_ar, active: true });
const groups: CatalogGroup[] = [
  { ...s("g1", "FMCG — Alimentation", "FMCG — Food", "المواد الغذائية"),
    sectors: [s("oils", "Huiles alimentaires", "Edible oils", "زيوت المائدة"), s("sugar", "Sucre", "Sugar", "السكر")] },
  { ...s("g2", "Automobile et mobilité", "Automotive", "السيارات والتنقل"),
    sectors: [s("trucks", "Poids lourds et camions", "Heavy trucks", "الشاحنات"), s("vp", "Véhicules particuliers (VP)", "Passenger cars", "السيارات السياحية")] },
];
const ids = (q: string, hide?: Set<string>) => filterSectors(groups, q, hide).flatMap((x) => x.sectors.map((y) => y.id));

describe("sector search", () => {
  it("matches the start of words, in any language, without accents", () => {
    expect(ids("hui")).toEqual(["oils"]);
    expect(ids("HUILE")).toEqual(["oils"]);
    expect(ids("vehic")).toEqual(["vp"]);
    expect(ids("vp")).toEqual(["vp"]);
    expect(ids("heavy")).toEqual(["trucks"]);
    expect(ids("الشاح")).toEqual(["trucks"]);
    expect(ids("poids cam")).toEqual(["trucks"]);
    expect(ids("ile")).toEqual([]);                  // not in the middle of a word
  });
  it("a group name finds its sectors; empty query lists everything", () => {
    expect(ids("automobile")).toEqual(["trucks", "vp"]);
    expect(ids("")).toHaveLength(4);
    expect(ids("", new Set(["sugar"]))).toHaveLength(3);
  });
  it("folds Arabic letter variants", () => {
    expect(fold("أإآة")).toBe("اااه");
  });
});
