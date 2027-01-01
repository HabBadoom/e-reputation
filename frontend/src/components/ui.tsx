"use client";

import { useEffect, useState, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode } from "react";
import { ApiError } from "@/lib/api";
import { hasMessage, LOCALES, type MessageKey } from "@/lib/i18n";
import { applyChoice, readChoice, type ThemeChoice } from "@/lib/theme";
import { useI18n } from "./providers";

type Variant = "primary" | "ghost" | "danger";
const variants: Record<Variant, string> = {
  // Fluo (volt) in both themes: the startup signature; glows on hover.
  primary: "bg-volt font-semibold text-volt-ink shadow-[0_1px_0_rgba(0,0,0,.06)] hover:bg-volt-strong hover:shadow-[0_0_20px_rgba(182,255,59,.55)] disabled:bg-paper-sunk disabled:text-ink-mute disabled:shadow-none",
  ghost: "border border-line bg-paper-raised text-ink hover:border-ink-mute hover:bg-paper-sunk",
  danger: "border border-signal-neg/30 text-signal-neg hover:bg-signal-neg/5",
};

export function Button({
  variant = "primary",
  className = "",
  ...p
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  return (
    <button
      {...p}
      className={`inline-flex items-center justify-center gap-2 rounded-full px-4 py-2 text-sm font-medium transition-all duration-150 active:scale-[.98] disabled:cursor-not-allowed ${variants[variant]} ${className}`}
    />
  );
}

export function Field({
  label,
  hint,
  error,
  ...p
}: InputHTMLAttributes<HTMLInputElement> & { label: string; hint?: string; error?: string }) {
  return (
    <label className="block">
      <span className="label">{label}</span>
      <input {...p} className="field" aria-invalid={!!error} />
      {hint && !error && <span className="mt-1 block text-xs text-ink-mute">{hint}</span>}
      {error && <span className="mt-1 block text-xs text-signal-neg">{error}</span>}
    </label>
  );
}

export function Card({ title, action, children, className = "" }: {
  title?: ReactNode; action?: ReactNode; children: ReactNode; className?: string;
}) {
  return (
    <section className={`card ${className}`}>
      {(title || action) && (
        <header className={`flex flex-wrap items-center justify-between gap-2 px-5 py-3 ${children != null && children !== false ? "border-b border-line" : ""}`}>
          <h2 className="text-sm font-semibold">{title}</h2>
          {action}
        </header>
      )}
      {children != null && children !== false && <div className="p-5">{children}</div>}
    </section>
  );
}

const tones = {
  neutral: "bg-paper-sunk text-ink-soft",
  brand: "bg-volt/25 text-brand-strong dark:bg-volt/15",
  warn: "bg-signal-warn/10 text-signal-warn",
  neg: "bg-signal-neg/10 text-signal-neg",
} as const;

export function Badge({ tone = "neutral", children }: { tone?: keyof typeof tones; children: ReactNode }) {
  return <span className={`inline-flex rounded px-1.5 py-0.5 text-xs font-medium ${tones[tone]}`}>{children}</span>;
}

/** Call to action shown when a plan limit stops the client: choose a higher plan (the request
 * goes to the AynPulse team; the account keeps working with its current plan meanwhile). */
export function UpgradeLink({ className = "" }: { className?: string }) {
  const { t } = useI18n();
  return (
    <a href="/subscription#plans"
       className={`inline-flex items-center rounded-full bg-volt px-3 py-1 text-xs font-semibold text-volt-ink hover:bg-volt-strong hover:shadow-[0_0_14px_rgba(182,255,59,.55)] ${className}`}>
      {t("bill.upgradeCta")}
    </a>
  );
}

export function ErrorBanner({ error }: { error: unknown }) {
  const { t } = useI18n();
  if (!error) return null;
  // Known error codes get a translated message; otherwise the server's (English) message.
  const key = error instanceof ApiError ? `err.${error.code}` : "";
  const msg = hasMessage(key) ? t(key)
    : error instanceof ApiError && error.status === 403 ? t("err.forbidden")
    : error instanceof ApiError ? error.message : t("common.error");
  const rid = error instanceof ApiError ? error.requestId : undefined;
  const upgrade = error instanceof ApiError && error.code === "plan_limit_reached";
  return (
    <div role="alert" className="rounded border border-signal-neg/30 bg-signal-neg/5 px-3 py-2 text-sm text-signal-neg">
      {msg}
      {rid && <span className="ms-2 font-mono text-xs opacity-60">#{rid.slice(0, 8)}</span>}
      {upgrade && <UpgradeLink className="ms-3" />}
    </div>
  );
}

export function fieldErrors(error: unknown): Record<string, string> {
  if (!(error instanceof ApiError) || error.code !== "validation_error") return {};
  const out: Record<string, string> = {};
  for (const d of (error.details as { loc: (string | number)[]; msg: string }[]) ?? []) {
    out[String(d.loc[d.loc.length - 1])] = d.msg;
  }
  return out;
}

export function LangSwitcher({ onNav = false }: { onNav?: boolean }) {
  const { locale, setLocale, t } = useI18n();
  return (
    <div className="flex gap-1 text-xs" role="group" aria-label="Language">
      {LOCALES.map((l) => (
        <button
          key={l}
          onClick={() => setLocale(l)}
          aria-pressed={l === locale}
          className={`rounded px-2.5 py-2 md:px-2 md:py-1 ${l === locale ? (onNav ? "bg-volt text-volt-ink" : "bg-volt font-medium text-volt-ink")
            : (onNav ? "text-nav-text hover:bg-nav-hover" : "text-ink-soft hover:bg-paper-sunk")}`}
        >
          {t(`lang.${l}`)}
        </button>
      ))}
    </div>
  );
}

export function ThemeSwitcher() {
  const { t } = useI18n();
  const [choice, setChoice] = useState<ThemeChoice>("system");
  useEffect(() => setChoice(readChoice()), []);
  const options: { v: ThemeChoice; icon: string }[] = [{ v: "light", icon: "☀" }, { v: "dark", icon: "☾" }, { v: "system", icon: "◐" }];
  return (
    <div className="flex gap-1 text-xs" role="group" aria-label={t("theme.label")}>
      {options.map((o) => (
        <button key={o.v} type="button" aria-pressed={choice === o.v} title={t(`theme.${o.v}` as MessageKey)}
                onClick={() => { applyChoice(o.v); setChoice(o.v); }}
                className={`rounded px-2.5 py-2 md:px-2 md:py-1 ${choice === o.v ? "bg-volt text-volt-ink" : "text-nav-text hover:bg-nav-hover"}`}>
          <span aria-hidden>{o.icon}</span> {t(`theme.${o.v}` as MessageKey)}
        </button>
      ))}
    </div>
  );
}

export function Spinner() {
  const { t } = useI18n();
  return <p className="py-8 text-center text-sm text-ink-mute">{t("common.loading")}</p>;
}
