/** Shared muted treatment for a cancelled visit. The label stays readable. */
export function CancelledLabel({ compact = false }: { compact?: boolean }) {
  return (
    <span
      className={`inline-flex items-center rounded bg-neutral-200/90 font-semibold uppercase tracking-wider text-neutral-600 ${
        compact ? "px-1 py-px text-[9px]" : "px-1.5 py-0.5 text-[10px]"
      }`}
    >
      CANCELLED
    </span>
  );
}

export const cancelledSurface = "border-[#ddd8d0] bg-[#ebe8e2] text-ink/45";
export const cancelledText = "line-through decoration-neutral-400";
