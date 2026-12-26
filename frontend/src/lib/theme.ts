"use client";

// Light / dark / system theme. The choice is kept in localStorage ("ap_theme"); html.dark is
// set before the first paint by THEME_SCRIPT (layout.tsx), then kept in step here. Printable
// pages (/print/…, PDF reports) are always light.
import { useEffect, useState } from "react";

export type ThemeChoice = "light" | "dark" | "system";
export const THEME_KEY = "ap_theme";
export const THEME_EVENT = "ap-theme";

export const THEME_SCRIPT = `(function(){try{var c=localStorage.getItem("${THEME_KEY}")||"system";
var d=c==="dark"||(c==="system"&&matchMedia("(prefers-color-scheme: dark)").matches);
if(location.pathname.indexOf("/print")===0)d=false;
document.documentElement.classList.toggle("dark",d);}catch(e){}})();`;

export function readChoice(): ThemeChoice {
  try {
    const v = localStorage.getItem(THEME_KEY);
    return v === "light" || v === "dark" ? v : "system";
  } catch {
    return "system";
  }
}

export function isDark(): boolean {
  return typeof document !== "undefined" && document.documentElement.classList.contains("dark");
}

export function applyChoice(c: ThemeChoice): void {
  try { localStorage.setItem(THEME_KEY, c); } catch { /* private mode: this page only */ }
  const dark = (c === "dark" || (c === "system" && matchMedia("(prefers-color-scheme: dark)").matches))
    && !location.pathname.startsWith("/print");
  document.documentElement.classList.toggle("dark", dark);
  window.dispatchEvent(new Event(THEME_EVENT));
}

/** "dark" or "light", following changes (toggle, system setting). */
export function useThemeMode(): "dark" | "light" {
  const [mode, setMode] = useState<"dark" | "light">("light");
  useEffect(() => {
    const sync = () => setMode(isDark() ? "dark" : "light");
    sync();
    const mq = matchMedia("(prefers-color-scheme: dark)");
    const onSystem = () => { if (readChoice() === "system") applyChoice("system"); };
    window.addEventListener(THEME_EVENT, sync);
    mq.addEventListener("change", onSystem);
    return () => { window.removeEventListener(THEME_EVENT, sync); mq.removeEventListener("change", onSystem); };
  }, []);
  return mode;
}
