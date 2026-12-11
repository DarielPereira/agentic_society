import { type ReactNode, useEffect, useId, useRef } from "react";

interface MatrixDialogProps {
  open: boolean;
  title: string;
  subtitle?: string;
  onClose: () => void;
  children: ReactNode;
}

/**
 * Native <dialog> modal following Modern Web Guidance:
 * - Opens via showModal() (no manual role="dialog", aria-modal, or focus trap)
 * - Uses closedby="any" with pointer-coordinate light-dismiss fallback
 * - Uses CSS overscroll-behavior containment without mutating body overflow
 */
export function MatrixDialog({ open, title, subtitle, onClose, children }: MatrixDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const titleId = useId();

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) {
      return;
    }
    if (open) {
      if (!dialog.open) {
        dialog.showModal();
      }
    } else if (dialog.open) {
      dialog.close();
    }
  }, [open]);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) {
      return;
    }

    const handleClose = () => {
      dialog.returnValue = "";
      onClose();
    };
    dialog.addEventListener("close", handleClose);

    // Fallback light-dismiss for browsers without native closedby support
    const supportsClosedBy =
      typeof HTMLDialogElement !== "undefined" && "closedBy" in HTMLDialogElement.prototype;
    let pressedOutside = false;

    const isOutside = (e: PointerEvent): boolean => {
      const rect = dialog.getBoundingClientRect();
      return (
        e.clientX < rect.left ||
        e.clientX > rect.right ||
        e.clientY < rect.top ||
        e.clientY > rect.bottom
      );
    };

    const onPointerDown = (e: PointerEvent) => {
      pressedOutside = isOutside(e);
    };
    const onPointerUp = (e: PointerEvent) => {
      if (pressedOutside && isOutside(e) && dialog.open) {
        dialog.close();
      }
      pressedOutside = false;
    };

    if (!supportsClosedBy) {
      dialog.addEventListener("pointerdown", onPointerDown);
      dialog.addEventListener("pointerup", onPointerUp);
    }

    return () => {
      dialog.removeEventListener("close", handleClose);
      if (!supportsClosedBy) {
        dialog.removeEventListener("pointerdown", onPointerDown);
        dialog.removeEventListener("pointerup", onPointerUp);
      }
    };
  }, [onClose]);

  const dialogAttrs = { closedby: "any" } as Record<string, string>;

  return (
    <dialog
      ref={dialogRef}
      className="mx-dialog rounded-sm"
      aria-labelledby={titleId}
      {...dialogAttrs}
    >
      <div className="flex items-start justify-between gap-4 border-b border-[var(--mx-border)] bg-[var(--mx-surface-elevated)] px-5 py-3.5">
        <div>
          <h1 id={titleId} className="font-pixel text-sm text-[var(--mx-accent-bright)]">
            {title}
          </h1>
          {subtitle ? (
            <p className="mt-1 font-mono-code text-xs text-[var(--mx-text-muted)]">{subtitle}</p>
          ) : null}
        </div>
        <button
          type="button"
          onClick={() => dialogRef.current?.close()}
          aria-label="Close modal"
          className="mx-btn-ghost rounded-xs px-2.5 py-1 text-xs"
        >
          [X]
        </button>
      </div>
      <div className="mx-scroll overflow-y-auto px-5 py-4">{children}</div>
    </dialog>
  );
}
