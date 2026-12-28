// Navigation icons (24×24, stroke = currentColor), drawn for AynPulse in a line style: no
// icon library to download, crisp at any size, they follow the theme's colour.
const P: Record<string, string[]> = {
  "/dashboard": ["M3 13h8V3H3z", "M13 21h8V11h-8z", "M13 3v6h8V3z", "M3 21h8v-6H3z"],
  "/brands": ["M20.6 13.4 13.4 20.6a2 2 0 0 1-2.8 0L3 13V3h10l7.6 7.6a2 2 0 0 1 0 2.8Z", "M7.5 7.5h.01"],
  "/monitoring": ["M2 12h4l3-8 4 16 3-8h6"],
  "/coverage": ["M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Z", "M3 12h18", "M12 3a14 14 0 0 1 0 18", "M12 3a14 14 0 0 0 0 18"],
  "/mentions": ["M21 12a8 8 0 0 1-11.6 7.1L3 21l1.9-6.4A8 8 0 1 1 21 12Z", "M8 11h8", "M8 14.5h5"],
  "/analytics": ["M4 20V10", "M10 20V4", "M16 20v-7", "M22 20H2"],
  "/alerts": ["M6 16V11a6 6 0 1 1 12 0v5l1.5 2h-15Z", "M10 20a2 2 0 0 0 4 0"],
  "/reports": ["M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9Z", "M14 3v6h6", "M8 13h8", "M8 17h5"],
  "/admin/collectors": ["M3 5h18v14H3z", "M3 9h18", "M6.5 7h.01", "M9 7h.01"],
  "/admin/agents": ["M12 3v3", "M5 8h14v11H5z", "M9 13h.01", "M15 13h.01", "M9.5 16.5h5", "M2 13h3", "M19 13h3"],
  "/sources": ["M4 11a9 9 0 0 1 9 9", "M4 4a16 16 0 0 1 16 16", "M5 19h.01"],
  "/admin/nlp": ["M4 7V4h16v3", "M9 20h6", "M12 4v16"],
  "/team": ["M16 20v-1a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v1", "M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8Z", "M22 20v-1a4 4 0 0 0-3-3.9", "M16 3.1a4 4 0 0 1 0 7.8"],
  "/admin/audit": ["M12 3 4 6v6c0 5 3.4 8.3 8 9 4.6-.7 8-4 8-9V6Z", "m9 12 2 2 4-4"],
  "/subscription": ["M3 6h18v12H3z", "M3 10h18", "M7 15h4"],
  "/settings": ["M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z", "M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1Z"],
  "/account": ["M20 21v-1a5 5 0 0 0-5-5H9a5 5 0 0 0-5 5v1", "M12 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8Z"],
  "/admin": ["M12 2 3 7l9 5 9-5Z", "m3 12 9 5 9-5", "m3 17 9 5 9-5"],
  "/admin/organizations": ["M4 21V5l8-3v19", "M12 8h8v13", "M2 21h20", "M8 8h.01", "M8 12h.01", "M8 16h.01", "M16 12h.01", "M16 16h.01"],
  "/admin/subscriptions": ["M3 6h18v12H3z", "M3 10h18", "M7 15h4"],
  "/admin/connectors": ["M9 3v5", "M15 3v5", "M6 8h12v3a6 6 0 0 1-12 0Z", "M12 17v4"],
  "/admin/social": ["M18 8a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z", "M6 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z", "M18 22a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z", "m8.6 13.5 6.8 4", "m15.4 6.5-6.8 4"],
  "/admin/scanner": ["M4 8V4h4", "M16 4h4v4", "M20 16v4h-4", "M8 20H4v-4", "M4 12h16"],
  "/admin/queues": ["M4 6h16", "M4 12h10", "M4 18h6", "M18 14v7", "m15 18 3 3 3-3"],
  "/admin/team": ["M16 20v-1a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v1", "M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8Z", "m16 11 2 2 4-4"],
  "/admin/plans": ["M12 3 3 8l9 5 9-5Z", "M3 13l9 5 9-5"],
  "/admin/sectors": ["M4 4h7v7H4z", "M13 4h7v7h-7z", "M4 13h7v7H4z", "M13 13h7v7h-7z"],
};

export function NavIcon({ href, className = "h-[18px] w-[18px]" }: { href: string; className?: string }) {
  const paths = P[href];
  if (!paths) return null;
  return (
    <svg viewBox="0 0 24 24" className={`shrink-0 ${className}`} fill="none" stroke="currentColor"
         strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      {paths.map((d) => <path key={d} d={d} />)}
    </svg>
  );
}
