/** Wordmark: "Ayn" + a pulsing volt dot + "Pulse". For dark backgrounds. `still`: no animation
 *  nor glow (printed pages). */
export function Logo({ still = false, className = "text-lg" }: { still?: boolean; className?: string }) {
  return (
    <span className={`inline-flex items-center gap-[0.35em] font-display font-bold tracking-tight text-white ${className}`} dir="ltr">
      <span className="relative inline-flex h-[0.55em] w-[0.55em]" aria-hidden>
        {!still && <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-volt opacity-60 motion-reduce:hidden" />}
        <span className={`relative inline-flex h-full w-full rounded-full bg-volt ${still ? "" : "shadow-[0_0_10px_#b6ff3b]"}`} />
      </span>
      <span>Ayn<span className="text-volt">Pulse</span></span>
    </span>
  );
}
