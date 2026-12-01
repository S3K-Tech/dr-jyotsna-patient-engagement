import type { ReactNode } from "react";
import { createPortal } from "react-dom";

/**
 * Full-viewport modal layer.
 *
 * Portaled to document.body so it is not trapped in a parent stacking context
 * (sticky calendar headers, overflow, transform). z-50 sits above in-page
 * layers such as the appointment drawer (z-20).
 */
export function ModalOverlay({
  children,
  labelledBy,
}: {
  children: ReactNode;
  labelledBy: string;
}) {
  const overlay = (
    <div
      className="fixed inset-0 z-50 grid place-items-center bg-ink/40 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby={labelledBy}
    >
      {children}
    </div>
  );
  if (typeof document === "undefined") return overlay;
  return createPortal(overlay, document.body);
}
