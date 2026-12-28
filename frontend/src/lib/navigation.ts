import type { MessageKey } from "./i18n";

// Single definition of the menus (side bar on computers, drawer on phones). Hiding an entry is
// only presentation: the API checks the permission on every request.
/** `exact`: current on its own address only (home of a space). */
export interface NavEntry { href: string; key: MessageKey; perm?: string; exact?: boolean }
export interface NavSection { id: string; title: MessageKey; items: NavEntry[] }

/** Client workspace: business features only, no technical entry. */
export const CLIENT_NAV: NavSection[] = [
  { id: "steering", title: "nav.sec.steering", items: [
    { href: "/dashboard", key: "nav.dashboard" },
    { href: "/brands", key: "nav.brands" },
  ] },
  { id: "monitoring", title: "nav.sec.monitoring", items: [
    { href: "/monitoring", key: "nav.monitoring", perm: "monitoring:read" },
    { href: "/coverage", key: "nav.coverage", perm: "monitoring:read" },
    { href: "/mentions", key: "nav.mentions", perm: "mentions:read" },
    { href: "/alerts", key: "nav.alerts", perm: "alerts:read" },
  ] },
  { id: "intelligence", title: "nav.sec.intelligence", items: [
    { href: "/analytics", key: "nav.analytics", perm: "mentions:read" },
    { href: "/reports", key: "nav.reports", perm: "reports:read" },
  ] },
  { id: "organization", title: "nav.sec.organization", items: [
    { href: "/sources", key: "nav.sources", perm: "sources:read" },
    { href: "/team", key: "nav.team" },
    { href: "/settings", key: "nav.settings" },
    { href: "/subscription", key: "nav.billing", perm: "billing:read" },
  ] },
  { id: "personal", title: "nav.sec.personal", items: [
    { href: "/account", key: "nav.account" },
  ] },
];

/** Administration console (/admin): AynPulse staff only. Only pages that exist are listed. */
export const ADMIN_NAV: NavSection[] = [
  { id: "overview", title: "nav.sec.platform", items: [
    { href: "/admin", key: "nav.a.overview", exact: true },
    { href: "/admin/organizations", key: "nav.a.organizations" },
    { href: "/admin/subscriptions", key: "nav.a.subscriptions" },
  ] },
  { id: "technical", title: "nav.sec.technical", items: [
    { href: "/admin/connectors", key: "nav.a.connectors" },
    { href: "/admin/social", key: "adm.tab.social" },
    { href: "/admin/collectors", key: "nav.a.collectors" },
    { href: "/admin/scanner", key: "adm.tab.scanner" },
    { href: "/admin/agents", key: "nav.agents" },
    { href: "/admin/nlp", key: "nav.nlp" },
  ] },
  { id: "management", title: "nav.sec.management", items: [
    { href: "/admin/plans", key: "nav.a.plans" },
    { href: "/admin/sectors", key: "adm.tab.sectors" },
    { href: "/admin/audit", key: "nav.audit" },
  ] },
];

/** Client menu, limited to what the member may read. */
export function clientMenu(permissions: string[]): NavSection[] {
  return CLIENT_NAV
    .map((s) => ({ ...s, items: s.items.filter((n) => !n.perm || permissions.includes(n.perm)) }))
    .filter((s) => s.items.length > 0);
}

/** Where a person lands after signing in. */
export const homeFor = (u: { is_platform_admin: boolean }) => (u.is_platform_admin ? "/admin" : "/dashboard");

export const isActive = (path: string, n: Pick<NavEntry, "href" | "exact">) =>
  path === n.href || (!n.exact && path.startsWith(n.href + "/"));
