/** @type {import('next').NextConfig} */
const backend = process.env.REPINTEL_BACKEND_URL ?? "http://localhost:8000";

const securityHeaders = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
];

export default {
  reactStrictMode: true,
  poweredByHeader: false,
  output: "standalone",
  // Same-origin proxy: the browser only ever talks to the Next.js origin, so auth cookies
  // can be httpOnly + SameSite=Lax and no CORS is needed.
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${backend}/api/:path*` }];
  },
  // Former addresses (bookmarks, e-mails already sent). The query string is kept.
  async redirects() {
    return [
      ["/billing", "/subscription"],
      ["/browser", "/admin/collectors"],
      ["/ai-agents", "/admin/agents"],
      ["/nlp", "/admin/nlp"],
      ["/audit", "/admin/audit"],
      ["/admin/tenants/:id", "/admin/organizations/:id"],
    ].map(([source, destination]) => ({ source, destination, permanent: false }));
  },
  async headers() {
    return [{ source: "/:path*", headers: securityHeaders }];
  },
};
