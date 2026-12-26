"use client";

import { useEffect, useState, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode } from "react";
import { ApiError } from "@/lib/api";
import { hasMessage, LOCALES, type MessageKey } from "@/lib/i18n";
import { applyChoice, readChoice, type ThemeChoice } from "@/lib/theme";
import { useI18n } from "./providers";

type Variant = "primary" | "ghost" | "danger";
const variants: Record<Variant, string> = {
  primary: "bg-volt font-semibold text-volt-ink hover:bg-volt-strong hover:shadow-[0_0_20px_rgba(182,255,59,.55)] disabled:bg-paper-sunk disabled:text-ink-mute disabled:shadow-none",
  ghost: "border border-line bg-paper-raised text-ink hover:border-ink-mute hover:bg-paper-sunk",
  danger: "border border-signal-neg/30 text-signal-neg hover:bg-signal-neg/5",
};

/** The classes of a button, for a link that should look like one (`<Link className=…>`). */
export const buttonClass = (variant: Variant = "primary", className = "") =>
  `inline-flex items-center justify-center gap-2 rounded-full px-4 py-2 text-sm font-medium transition-all duration-150 active:scale-[.98] ${variants[variant]} ${className}`;

export function Button({
  variant = "primary",
  className = "",
  ...p
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  return (
    <button
      {...p}
      className={`inline-flex items-center justify-center gap-2 rounded px-3.5 py-2 text-sm font-medium transition-colors disabled:cursor-not-allowed ${variants[variant]} ${className}`}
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
        <header className="flex items-center justify-between gap-3 border-b border-line px-5 py-3">
          <h2 className="min-w-0 text-sm font-semibold">{title}</h2>
          {action}
        </header>
      )}
      <div className="p-5">{children}</div>
    </section>
  );
}

const tones = {
  neutral: "bg-paper-sunk text-ink-soft",
  brand: "bg-volt/25 text-brand-strong dark:bg-volt/15",
  warn: "bg-signal-warn/10 text-signal-warn",
  pos: "bg-signal-pos/10 text-signal-pos",
  neg: "bg-signal-neg/10 text-signal-neg",
} as const;

export function Badge({ tone = "neutral", children }: { tone?: keyof typeof tones; children: ReactNode }) {
  return <span className={`inline-flex rounded px-1.5 py-0.5 text-xs font-medium ${tones[tone]}`}>{children}</span>;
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
  return (
    <div role="alert" className="rounded border border-signal-neg/30 bg-signal-neg/5 px-3 py-2 text-sm text-signal-neg">
      {msg}
      {rid && <span className="ms-2 font-mono text-xs opacity-60">#{rid.slice(0, 8)}</span>}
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

/** Light / dark / auto (icons only: the header is small on phones). */
export function ThemeSwitcher() {
  const { t } = useI18n();
  const [choice, setChoice] = useState<ThemeChoice>("system");
  useEffect(() => setChoice(readChoice()), []);
  const options: { v: ThemeChoice; icon: string }[] = [{ v: "light", icon: "☀" }, { v: "dark", icon: "☾" }, { v: "system", icon: "◐" }];
  return (
    <div className="flex gap-0.5 text-xs" role="group" aria-label={t("theme.label")}>
      {options.map((o) => (
        <button key={o.v} type="button" aria-pressed={choice === o.v} title={t(`theme.${o.v}` as MessageKey)}
                aria-label={t(`theme.${o.v}` as MessageKey)}
                onClick={() => { applyChoice(o.v); setChoice(o.v); }}
                className={`rounded px-1.5 py-1 ${choice === o.v ? "bg-volt text-volt-ink" : "text-nav-text hover:bg-nav-hover hover:text-white"}`}>
          {o.icon}
        </button>
      ))}
    </div>
  );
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
          className={`rounded px-2 py-1 ${l === locale ? "bg-volt font-medium text-volt-ink"
            : onNav ? "text-nav-text hover:bg-nav-hover hover:text-white" : "text-ink-soft hover:bg-paper-sunk"}`}
        >
          {t(`lang.${l}`)}
        </button>
      ))}
    </div>
  );
}

export function Spinner() {
  const { t } = useI18n();
  return <p className="py-8 text-center text-sm text-ink-mute">{t("common.loading")}</p>;
}
