import { describe, expect, it } from "vitest";
import { LOCALES, translate } from "./i18n";
import { isActive, menuFor } from "./navigation";

const READ = ["tenant:read", "members:read", "brands:read", "monitoring:read", "mentions:read", "sources:read",
  "alerts:read", "reports:read", "browser:read", "ai:read"];
const OWNER = [...READ, "audit:read", "billing:read", "billing:manage"];
const hrefs = (perms: string[], admin = false) => menuFor(perms, admin).flatMap((s) => s.items.map((i) => i.href));
const TECHNICAL = ["/admin", "/browser", "/ai-agents", "/nlp", "/audit"];

describe("client menu", () => {
  it("follows the agreed sections and order for an owner", () => {
    expect(menuFor(OWNER, false).map((s) => [s.id, s.items.map((i) => i.href)])).toEqual([
      ["steering", ["/dashboard", "/brands"]],
      ["monitoring", ["/monitoring", "/coverage", "/mentions", "/alerts"]],
      ["intelligence", ["/analytics", "/reports"]],
      ["organization", ["/sources", "/team", "/settings", "/subscription"]],
      ["personal", ["/account"]],
    ]);
  });
  it("never lists a technical entry, whatever the client's permissions", () => {
    for (const perms of [READ, OWNER]) expect(hrefs(perms).filter((h) => TECHNICAL.includes(h))).toEqual([]);
  });
  it("shows the subscription only with the billing permission", () => {
    expect(hrefs(READ)).not.toContain("/subscription");
    expect(hrefs(OWNER)).toContain("/subscription");
  });
  it("drops empty sections", () => {
    expect(menuFor([], false).map((s) => s.id)).toEqual(["steering", "organization", "personal"]);
  });
});

describe("platform administrator menu", () => {
  it("keeps every technical page reachable", () => {
    expect(hrefs(OWNER, true)).toEqual(expect.arrayContaining(TECHNICAL));
  });
});

it("every label exists in the three languages", () => {
  for (const l of LOCALES) for (const s of menuFor(OWNER, true)) {
    for (const k of [s.title, ...s.items.map((i) => i.key)]) {
      expect(translate(l, k)).not.toBe(k);
      expect(translate(l, k).trim()).not.toBe("");
    }
  }
});

it("marks the current entry, sub-pages included, without prefix collisions", () => {
  expect(isActive("/brands/123", "/brands")).toBe(true);
  expect(isActive("/brands", "/brands")).toBe(true);
  expect(isActive("/brandsx", "/brands")).toBe(false);
});
