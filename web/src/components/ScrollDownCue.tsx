import { type RefObject, useEffect, useState } from "react";

interface ScrollDownCueProps {
  hidden: boolean;
  workspaceRef?: RefObject<HTMLElement | null> | undefined;
  onScrollNext: () => void;
}

const BOTTOM_THRESHOLD_PX = 48;
/** Hide once #arena-workspace top rises above 35% of viewport height (~65%+ screen coverage). */
const WORKSPACE_DOMINANCE_RATIO = 0.35;

function computeShouldShowCue(workspaceEl: HTMLElement | null): boolean {
  if (typeof window === "undefined" || typeof document === "undefined") {
    return false;
  }
  const scrollHeight = document.documentElement.scrollHeight;
  const scrollY = window.scrollY || document.documentElement.scrollTop || 0;
  const hasMoreBelow = scrollHeight - (scrollY + window.innerHeight) > BOTTOM_THRESHOLD_PX;
  if (!hasMoreBelow) {
    return false;
  }
  if (workspaceEl) {
    const rect = workspaceEl.getBoundingClientRect();
    if (rect.top <= window.innerHeight * WORKSPACE_DOMINANCE_RATIO) {
      return false;
    }
  }
  return true;
}

export function ScrollDownCue({ hidden, workspaceRef, onScrollNext }: ScrollDownCueProps) {
  const [shouldShow, setShouldShow] = useState<boolean>(() =>
    computeShouldShowCue(workspaceRef?.current ?? null),
  );

  useEffect(() => {
    if (typeof window === "undefined") {
      return;
    }
    let rafId: number | null = null;
    let scheduled = false;
    const sync = () => {
      scheduled = false;
      rafId = null;
      setShouldShow(computeShouldShowCue(workspaceRef?.current ?? null));
    };
    const scheduleSync = () => {
      if (!scheduled) {
        scheduled = true;
        rafId = window.requestAnimationFrame(sync);
      }
    };

    sync();
    window.addEventListener("scroll", scheduleSync, { passive: true });
    window.addEventListener("resize", scheduleSync, { passive: true });

    let observer: ResizeObserver | null = null;
    if (typeof ResizeObserver !== "undefined" && document.body) {
      observer = new ResizeObserver(scheduleSync);
      observer.observe(document.body);
    }

    return () => {
      window.removeEventListener("scroll", scheduleSync);
      window.removeEventListener("resize", scheduleSync);
      observer?.disconnect();
      if (rafId !== null) {
        window.cancelAnimationFrame(rafId);
      }
    };
  }, [workspaceRef]);

  const isVisible = !hidden && shouldShow;

  return (
    <button
      type="button"
      data-testid="scroll-down-cue"
      aria-label="Scroll down for more content"
      aria-hidden={!isVisible}
      tabIndex={isVisible ? 0 : -1}
      data-visible={isVisible ? "true" : "false"}
      onClick={onScrollNext}
      className={`fixed bottom-1.5 left-1/2 z-30 flex h-8 w-8 -translate-x-1/2 items-center justify-center rounded-full border border-emerald-400/35 bg-[#07110c]/88 text-emerald-300 shadow-[0_6px_22px_rgba(0,0,0,0.65),0_0_14px_rgba(74,222,128,0.16)] backdrop-blur-md transition-all duration-200 hover:border-emerald-300/60 hover:bg-[#0a1811]/95 hover:text-emerald-200 md:bottom-3 md:h-9 md:w-9 ${
        isVisible
          ? "pointer-events-auto translate-y-0 opacity-90"
          : "pointer-events-none translate-y-2 opacity-0"
      }`}
    >
      <svg
        aria-hidden="true"
        width="16"
        height="18"
        viewBox="0 0 14 16"
        fill="none"
        className="shrink-0"
      >
        <path
          d="M3 4.2L7 8.2L11 4.2"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinecap="round"
          strokeLinejoin="round"
          className="mx-scroll-cue-1"
        />
        <path
          d="M3 9.2L7 13.2L11 9.2"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinecap="round"
          strokeLinejoin="round"
          className="mx-scroll-cue-2"
        />
      </svg>
    </button>
  );
}
