import type { Metadata, Viewport } from "next";
import { cookies } from "next/headers";
import localFont from "next/font/local";
import { Providers } from "@/components/providers";
import { DEFAULT_LOCALE, LOCALE_COOKIE, dirOf, isLocale } from "@/lib/i18n";
import { THEME_SCRIPT } from "@/lib/theme";
import "./globals.css";

// System fonts: no build-time download (Google Fonts fetches made CI and image builds flaky),
// and lighter pages on mobile data. Arabic falls back to the platform's Arabic font.
// Titles only: Space Grotesk, shipped with the app (SIL OFL 1.1, floriankarsten/space-grotesk
// @ 03507d0), like AynPulse. Text stays in system fonts (light pages on mobile data).
const display = localFont({
  src: [
    { path: "./fonts/SpaceGrotesk-Medium.woff2", weight: "500", style: "normal" },
    { path: "./fonts/SpaceGrotesk-Bold.woff2", weight: "700", style: "normal" },
  ],
  variable: "--font-display", display: "swap",
});

export const metadata: Metadata = {
  title: "AynPulse Scanner",
  description: "Collecte de publications et de commentaires pour AynPulse",
  robots: { index: false },
};

export const viewport: Viewport = { width: "device-width", initialScale: 1 };

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const raw = (await cookies()).get(LOCALE_COOKIE)?.value;
  const locale = isLocale(raw) ? raw : DEFAULT_LOCALE;
  return (
    <html lang={locale} dir={dirOf(locale)} className={display.variable} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body className="min-h-screen font-sans">
        <Providers locale={locale}>{children}</Providers>
      </body>
    </html>
  );
}
