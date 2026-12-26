import type { Config } from "tailwindcss";

// Same system as the AynPulse app (logical utilities for RTL), with Scanner's own accent.
const v = (name: string) => `rgb(var(--c-${name}) / <alpha-value>)`;

export default {
  darkMode: "class",
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      // Same look as the AynPulse app: CSS variables (globals.css), light or html.dark, volt signature.
      colors: {
        ink: { DEFAULT: v("ink"), soft: v("ink-soft"), mute: v("ink-mute") },
        paper: { DEFAULT: v("paper"), raised: v("paper-raised"), sunk: v("paper-sunk") },
        line: v("line"),
        brand: { DEFAULT: v("brand"), strong: v("brand-strong"), tint: v("brand-tint") },
        volt: { DEFAULT: "#b6ff3b", strong: "#9ee81f", ink: "#0b1220" },
        nav: { DEFAULT: v("nav"), line: v("nav-line"), text: v("nav-text"), hover: v("nav-hover") },
        signal: { pos: v("pos"), neg: v("neg"), warn: v("warn"), info: v("info") },
      },
      boxShadow: { card: "0 1px 2px rgb(15 23 42 / 0.04), 0 1px 8px rgb(15 23 42 / 0.05)" },
      fontFamily: {
        sans: ["system-ui", "-apple-system", "Segoe UI", "Roboto", "Noto Sans", "Noto Sans Arabic",
               "Tahoma", "sans-serif"],
        mono: ["ui-monospace", "SFMono-Regular", "Menlo", "Consolas", "monospace"],
        display: ["var(--font-display)", "system-ui", "-apple-system", "Segoe UI", "Noto Sans Arabic", "sans-serif"],
      },
      borderRadius: { DEFAULT: "8px" },
    },
  },
  plugins: [],
} satisfies Config;
