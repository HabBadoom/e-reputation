import type { MessageKey } from "./i18n";

// Single definition of the menus (side bar on computers, drawer on phones). Hiding an entry is
// only presentation: the API checks the permission on every request.
/** `exact`: current on its own address only (home of a space). */
export interface NavEntry { href: string; key: MessageKey; perm?: string; exact?: boolean }
export interface NavSection { id: string; title: MessageKey; items: NavEntry[] }

/** Client workspace: business features only, no technical entry. */
export const CLIENT_NAV: NavSection[] = [
  { id: "steering", title: "nav.sec.steering", items: [
    { href: "/dashboard", key: "nav.dashboard", perm: "brands:read" },
    { href: "/brands", key: "nav.brands", perm: "brands:read" },
  ] },
  { id: "monitoring", title: "nav.sec.monitoring", items: [
    { href: "/monitoring", key: "nav.monitoring", perm: "monitoring:read" },
    { href: "/mentions", key: "nav.mentions", perm: "mentions:read" },
    { href: "/alerts", key: "nav.alerts", perm: "alerts:read" },
  ] },
  { id: "intelligence", title: "nav.sec.intelligence", items: [
    { href: "/analytics", key: "nav.analytics", perm: "mentions:read" },
    { href: "/reports", key: "nav.reports", perm: "reports:read" },
  ] },
  { id: "organization", title: "nav.sec.organization", items: [
    { href: "/sources", key: "nav.sources", perm: "sources:read" },
    { href: "/team", key: "nav.team", perm: "members:read" },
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
    { href: "/admin/organizations", key: "nav.a.organizations", perm: "customers:read" },
    { href: "/admin/mentions", key: "nav.a.mentions", perm: "nlp:manage" },
    { href: "/admin/subscriptions", key: "nav.a.subscriptions", perm: "subscriptions:read" },
  ] },
  { id: "technical", title: "nav.sec.technical", items: [
    { href: "/admin/connectors", key: "nav.a.connectors", perm: "connectors:manage" },
    { href: "/admin/social", key: "adm.tab.social", perm: "social:manage" },
    { href: "/admin/collectors", key: "nav.a.collectors", perm: "collectors:manage" },
    { href: "/admin/scanner", key: "adm.tab.scanner", perm: "scanner:manage" },
    { href: "/admin/agents", key: "nav.agents", perm: "agents:manage" },
    { href: "/admin/queues", key: "nav.a.queues", perm: "queues:read" },
    { href: "/admin/nlp", key: "nav.nlp", perm: "nlp:manage" },
  ] },
  { id: "management", title: "nav.sec.management", items: [
    { href: "/admin/plans", key: "nav.a.plans", perm: "plans:manage" },
    { href: "/admin/sectors", key: "adm.tab.sectors", perm: "sectors:manage" },
    { href: "/admin/team", key: "nav.a.team", perm: "staff:manage" },
    { href: "/admin/audit", key: "nav.audit", perm: "audit:read" },
  ] },
];

const visible = (nav: NavSection[], permissions: string[]): NavSection[] => nav
  .map((s) => ({ ...s, items: s.items.filter((n) => !n.perm || permissions.includes(n.perm)) }))
  .filter((s) => s.items.length > 0);

/** Client menu, limited to what the member may read. */
export const clientMenu = (permissions: string[]) => visible(CLIENT_NAV, permissions);

/** Console menu, limited to the internal role (`platform_capabilities`). */
export const adminMenu = (capabilities: string[]) => visible(ADMIN_NAV, capabilities);

/** Home of the client workspace: someone who only manages billing has no dashboard. */
export const clientHome = (permissions: string[]) => (permissions.includes("brands:read") ? "/dashboard" : "/subscription");

/** Where a person lands after signing in. */
export const homeFor = (u: { is_platform_admin: boolean; permissions: string[] }) =>
  (u.is_platform_admin ? "/admin" : clientHome(u.permissions));

export const isActive = (path: string, n: Pick<NavEntry, "href" | "exact">) =>
  path === n.href || (!n.exact && path.startsWith(n.href + "/"));

/** Is the page of this address in the person's menu? Addresses outside the menus are left to
 *  the page itself. */
export function mayOpen(nav: NavSection[], path: string, permissions: string[]): boolean {
  const entry = nav.flatMap((s) => s.items).find((n) => isActive(path, n));
  return !entry?.perm || permissions.includes(entry.perm);
}
