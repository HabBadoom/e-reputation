import type { MessageKey } from "./i18n";

// Single definition of the menus (side bar on computers, drawer on phones). Hiding an entry is
// only presentation: the API checks the permission on every request.
export interface NavEntry { href: string; key: MessageKey; perm?: string }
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

/** AynPulse staff only. */
export const PLATFORM_NAV: NavSection = { id: "platform", title: "nav.admin", items: [
  { href: "/admin", key: "nav.console" },
  { href: "/browser", key: "nav.browser", perm: "browser:read" },
  { href: "/ai-agents", key: "nav.agents", perm: "ai:read" },
  { href: "/nlp", key: "nav.nlp" },
  { href: "/audit", key: "nav.audit", perm: "audit:read" },
] };

export function menuFor(permissions: string[], isPlatformAdmin: boolean): NavSection[] {
  return [...CLIENT_NAV, ...(isPlatformAdmin ? [PLATFORM_NAV] : [])]
    .map((s) => ({ ...s, items: s.items.filter((n) => !n.perm || permissions.includes(n.perm)) }))
    .filter((s) => s.items.length > 0);
}

export const isActive = (path: string, href: string) => path === href || path.startsWith(href + "/");
