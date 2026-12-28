import { existsSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { LOCALES, translate } from "./i18n";
import { ADMIN_NAV, CLIENT_NAV, adminMenu, clientHome, clientMenu, homeFor, isActive, mayOpen } from "./navigation";

const READ = ["tenant:read", "members:read", "brands:read", "monitoring:read", "mentions:read", "sources:read",
  "alerts:read", "reports:read", "browser:read", "ai:read"];
const OWNER = [...READ, "billing:read", "billing:manage"];
const BILLING = ["tenant:read", "billing:read", "billing:manage"];
const hrefs = (perms: string[]) => clientMenu(perms).flatMap((s) => s.items.map((i) => i.href));
const ADMIN = ADMIN_NAV.flatMap((s) => s.items);

describe("client menu", () => {
  it("follows the agreed sections and order for an owner", () => {
    expect(clientMenu(OWNER).map((s) => [s.id, s.items.map((i) => i.href)])).toEqual([
      ["steering", ["/dashboard", "/brands"]],
      ["monitoring", ["/monitoring", "/coverage", "/mentions", "/alerts"]],
      ["intelligence", ["/analytics", "/reports"]],
      ["organization", ["/sources", "/team", "/settings", "/subscription"]],
      ["personal", ["/account"]],
    ]);
  });
  it("never lists an administration page, whatever the permissions", () => {
    for (const perms of [READ, OWNER]) expect(hrefs(perms).filter((h) => h.startsWith("/admin"))).toEqual([]);
  });
  it("shows the subscription only with the billing permission", () => {
    expect(hrefs(READ)).not.toContain("/subscription");
    expect(hrefs(OWNER)).toContain("/subscription");
  });
  it("drops empty sections", () => {
    expect(clientMenu([]).map((s) => s.id)).toEqual(["organization", "personal"]);
  });
  it("gives a billing manager the subscription, not the monitoring", () => {
    expect(hrefs(BILLING)).toEqual(["/settings", "/subscription", "/account"]);
    expect(clientHome(BILLING)).toBe("/subscription");
    expect(mayOpen(CLIENT_NAV, "/brands/12", BILLING)).toBe(false);
    expect(mayOpen(CLIENT_NAV, "/subscription", BILLING)).toBe(true);
    expect(mayOpen(CLIENT_NAV, "/start", BILLING)).toBe(true);        // not a menu entry
  });
});

describe("administration menu", () => {
  it("stays under /admin, without duplicates", () => {
    expect(ADMIN.every((i) => i.href === "/admin" || i.href.startsWith("/admin/"))).toBe(true);
    expect(new Set(ADMIN.map((i) => i.href)).size).toBe(ADMIN.length);
  });
});

describe("internal roles", () => {
  const menu = (caps: string[]) => adminMenu(caps).flatMap((s) => s.items.map((i) => i.href));
  it("opens only the overview without a capability", () => {
    expect(menu([])).toEqual(["/admin"]);
    expect(ADMIN.filter((i) => !i.perm).map((i) => i.href)).toEqual(["/admin"]);
  });
  it("follows the capabilities", () => {
    expect(menu(["overview:read", "customers:read"])).toEqual(["/admin", "/admin/organizations"]);
    expect(mayOpen(ADMIN_NAV, "/admin/organizations/1", ["customers:read"])).toBe(true);
    expect(mayOpen(ADMIN_NAV, "/admin/audit", ["customers:read"])).toBe(false);
  });
});

it("every entry leads to a page of the right space", () => {
  for (const i of ADMIN) expect(existsSync(`src/app/(platform)${i.href}/page.tsx`), i.href).toBe(true);
  for (const i of CLIENT_NAV.flatMap((s) => s.items)) expect(existsSync(`src/app/(app)${i.href}/page.tsx`), i.href).toBe(true);
});

it("every label exists in the three languages", () => {
  for (const l of LOCALES) for (const s of [...CLIENT_NAV, ...ADMIN_NAV]) {
    for (const k of [s.title, ...s.items.map((i) => i.key)]) {
      expect(translate(l, k)).not.toBe(k);
      expect(translate(l, k).trim()).not.toBe("");
    }
  }
});

it("lands each account in its own space", () => {
  expect(homeFor({ is_platform_admin: true, permissions: OWNER })).toBe("/admin");
  expect(homeFor({ is_platform_admin: false, permissions: OWNER })).toBe("/dashboard");
  expect(homeFor({ is_platform_admin: false, permissions: BILLING })).toBe("/subscription");
});

it("marks the current entry, sub-pages included, without prefix collisions", () => {
  expect(isActive("/brands/123", { href: "/brands" })).toBe(true);
  expect(isActive("/brandsx", { href: "/brands" })).toBe(false);
  expect(isActive("/admin/plans", { href: "/admin", exact: true })).toBe(false);
  expect(isActive("/admin", { href: "/admin", exact: true })).toBe(true);
});
