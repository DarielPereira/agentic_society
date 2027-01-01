import { useEffect, useState } from "react";

interface ScrollDownCueProps {
  hidden: boolean;
  onScrollNext: () => void;
}

const BOTTOM_THRESHOLD_PX = 48;

function computeHasMoreBelow(): boolean {
  if (typeof window === "undefined" || typeof document === "undefined") {
    return false;
  }
  const scrollHeight = document.documentElement.scrollHeight;
  const scrollY = window.scrollY || document.documentElement.scrollTop || 0;
  return scrollHeight - (scrollY + window.innerHeight) > BOTTOM_THRESHOLD_PX;
}

export function ScrollDownCue({ hidden, onScrollNext }: ScrollDownCueProps) {
  const [hasMoreBelow, setHasMoreBelow] = useState<boolean>(() => computeHasMoreBelow());

  useEffect(() => {
    if (typeof window === "undefined") {
      return;
    }
    let rafId: number | null = null;
    let scheduled = false;
    const sync = () => {
      scheduled = false;
      rafId = null;
      setHasMoreBelow(computeHasMoreBelow());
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
  }, []);

  const isVisible = !hidden && hasMoreBelow;

  return (
    <button
      type="button"
      data-testid="scroll-down-cue"
      aria-label="Scroll down for more content"
      aria-hidden={!isVisible}
      tabIndex={isVisible ? 0 : -1}
      data-visible={isVisible ? "true" : "false"}
      onClick={onScrollNext}
      className={`fixed bottom-3 left-1/2 z-30 flex -translate-x-1/2 items-center gap-1.5 rounded-full border border-emerald-400/35 bg-[#07110c]/88 px-3 py-1.5 text-emerald-300 shadow-[0_6px_22px_rgba(0,0,0,0.65),0_0_14px_rgba(74,222,128,0.16)] backdrop-blur-md transition-all duration-200 hover:border-emerald-300/60 hover:bg-[#0a1811]/95 hover:text-emerald-200 ${
        isVisible
          ? "pointer-events-auto translate-y-0 opacity-90"
          : "pointer-events-none translate-y-2 opacity-0"
      }`}
    >
      <svg
        aria-hidden="true"
        width="14"
        height="16"
        viewBox="0 0 14 16"
        fill="none"
        className="shrink-0"
      >
        <path
          d="M3 4.2L7 8.2L11 4.2"
          stroke="currentColor"
          strokeWidth="1.7"
          strokeLinecap="round"
          strokeLinejoin="round"
          className="mx-scroll-cue-1"
        />
        <path
          d="M3 9.2L7 13.2L11 9.2"
          stroke="currentColor"
          strokeWidth="1.7"
          strokeLinecap="round"
          strokeLinejoin="round"
          className="mx-scroll-cue-2"
        />
      </svg>
      <span className="font-mono-code text-[10px] font-semibold uppercase tracking-[0.14em]">
        MORE
      </span>
    </button>
  );
}
