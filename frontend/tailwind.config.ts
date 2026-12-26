import type { Config } from "tailwindcss";

// Use logical utilities (ms-/me-/ps-/pe-/start-/end-) everywhere so Arabic RTL works for free.
const v = (name: string) => `rgb(var(--c-${name}) / <alpha-value>)`;

export default {
  darkMode: "class",
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      // Colours are CSS variables (globals.css): light by default, dark under html.dark.
      colors: {
        ink: { DEFAULT: v("ink"), soft: v("ink-soft"), mute: v("ink-mute") },
        paper: { DEFAULT: v("paper"), raised: v("paper-raised"), sunk: v("paper-sunk") },
        line: v("line"),
        brand: { DEFAULT: v("brand"), strong: v("brand-strong"), tint: v("brand-tint") },
        "on-brand": v("on-brand"),
        volt: { DEFAULT: "#b6ff3b", strong: "#9ee81f", ink: "#0b1220" },   // the fluo signature
        nav: { DEFAULT: v("nav"), line: v("nav-line"), text: v("nav-text"), hover: v("nav-hover") },
        signal: { pos: v("pos"), neg: v("neg"), warn: v("warn"), info: v("info") },
      },
      boxShadow: { card: "0 1px 2px rgb(15 23 42 / 0.04), 0 1px 8px rgb(15 23 42 / 0.05)" },
      fontFamily: {
        sans: ["var(--font-sans)", "var(--font-arabic)", "system-ui", "sans-serif"],
        mono: ["var(--font-mono)", "ui-monospace", "monospace"],
        display: ["var(--font-display)", "var(--font-arabic)", "var(--font-sans)", "system-ui", "sans-serif"],
      },
      borderRadius: { DEFAULT: "8px" },
    },
  },
  plugins: [],
} satisfies Config;
