import { type ReactNode, useEffect, useId, useRef } from "react";

interface MatrixDialogProps {
  open: boolean;
  title: string;
  subtitle?: ReactNode;
  size?: "default" | "wide";
  headerExtra?: ReactNode;
  onClose: () => void;
  children: ReactNode;
}

/**
 * Native <dialog> modal following Modern Web Guidance:
 * - Opens via showModal() (no manual role="dialog", aria-modal, or focus trap)
 * - Uses closedby="any" with pointer-coordinate light-dismiss fallback
 * - Uses CSS overscroll-behavior containment without mutating body overflow
 */
export function MatrixDialog({
  open,
  title,
  subtitle,
  size = "default",
  headerExtra,
  onClose,
  children,
}: MatrixDialogProps) {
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
      className={size === "wide" ? "mx-dialog mx-dialog-wide" : "mx-dialog"}
      aria-labelledby={titleId}
      {...dialogAttrs}
    >
      <div className="shrink-0 border-b border-white/[0.08] bg-white/[0.02]">
        <div className="flex items-start justify-between gap-3 px-4 py-3 sm:gap-4 sm:px-6">
          <div className="min-w-0">
            <h1
              id={titleId}
              className="font-pixel text-sm text-[var(--mx-accent-bright)] sm:text-lg"
            >
              {title}
            </h1>
            {subtitle ? (
              <p className="mt-0.5 text-xs text-[var(--mx-text-muted)] sm:text-sm">{subtitle}</p>
            ) : null}
          </div>
          <button
            type="button"
            onClick={() => dialogRef.current?.close()}
            aria-label="Close modal"
            className="mx-btn-ghost shrink-0 px-2.5 py-1 text-xs"
          >
            ESC
          </button>
        </div>
        {headerExtra ? <div className="px-4 sm:px-6">{headerExtra}</div> : null}
      </div>
      <div className="mx-scroll overflow-y-auto px-4 py-3.5 sm:px-6 sm:py-4">{children}</div>
    </dialog>
  );
}
