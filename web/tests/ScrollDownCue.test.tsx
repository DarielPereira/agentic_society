import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ScrollDownCue } from "../src/components/ScrollDownCue";

function setScrollMetrics({
  scrollHeight,
  innerHeight,
  scrollY,
}: {
  scrollHeight: number;
  innerHeight: number;
  scrollY: number;
}) {
  Object.defineProperty(document.documentElement, "scrollHeight", {
    value: scrollHeight,
    configurable: true,
  });
  Object.defineProperty(window, "innerHeight", {
    value: innerHeight,
    configurable: true,
  });
  Object.defineProperty(window, "scrollY", {
    value: scrollY,
    configurable: true,
  });
}

describe("ScrollDownCue", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    setScrollMetrics({ scrollHeight: 0, innerHeight: 768, scrollY: 0 });
  });

  it("appears when scrollable content remains below, hides near bottom or when suppressed, and invokes onScrollNext on click", () => {
    const rafSpy = vi.spyOn(window, "requestAnimationFrame").mockImplementation((cb) => {
      cb(0);
      return 1;
    });
    const onScrollNext = vi.fn();

    setScrollMetrics({ scrollHeight: 1600, innerHeight: 700, scrollY: 0 });
    const { rerender } = render(<ScrollDownCue hidden={false} onScrollNext={onScrollNext} />);

    const cueButton = screen.getByRole("button", { name: /scroll down for more content/i });
    expect(cueButton).toHaveAttribute("data-visible", "true");
    // Arrows-only (no "MORE" text), centered closer to the bottom edge on mobile
    expect(cueButton).not.toHaveTextContent(/MORE/i);
    expect(cueButton).toHaveClass("bottom-1.5", "left-1/2", "-translate-x-1/2", "md:bottom-3");

    fireEvent.click(cueButton);
    expect(onScrollNext).toHaveBeenCalledTimes(1);

    // Scrolling near the bottom hides the cue cleanly
    setScrollMetrics({ scrollHeight: 1600, innerHeight: 700, scrollY: 880 });
    fireEvent.scroll(window);
    expect(cueButton).toHaveAttribute("data-visible", "false");

    // Scrolling back up reveals it again
    setScrollMetrics({ scrollHeight: 1600, innerHeight: 700, scrollY: 200 });
    fireEvent.scroll(window);
    expect(cueButton).toHaveAttribute("data-visible", "true");

    // When a modal is open (hidden=true), cue stays hidden
    rerender(<ScrollDownCue hidden={true} onScrollNext={onScrollNext} />);
    expect(cueButton).toHaveAttribute("data-visible", "false");

    rafSpy.mockRestore();
  });

  it("hides once the Tournaments / Agents Pool workspace already covers most of the viewport", () => {
    const rafSpy = vi.spyOn(window, "requestAnimationFrame").mockImplementation((cb) => {
      cb(0);
      return 1;
    });
    const workspaceEl = document.createElement("main");
    let workspaceTop = 620;
    workspaceEl.getBoundingClientRect = () =>
      ({
        top: workspaceTop,
        bottom: workspaceTop + 1200,
        left: 0,
        right: 1200,
        width: 1200,
        height: 1200,
        x: 0,
        y: workspaceTop,
        toJSON: () => ({}),
      }) as DOMRect;

    setScrollMetrics({ scrollHeight: 2400, innerHeight: 800, scrollY: 0 });
    render(
      <ScrollDownCue
        hidden={false}
        workspaceRef={{ current: workspaceEl }}
        onScrollNext={vi.fn()}
      />,
    );

    const cueButton = screen.getByTestId("scroll-down-cue");
    expect(cueButton).toHaveAttribute("data-visible", "true");

    // Once workspace scrolls into view covering most of the screen (top <= 35% of viewport), hide cue
    workspaceTop = 120;
    setScrollMetrics({ scrollHeight: 2400, innerHeight: 800, scrollY: 500 });
    fireEvent.scroll(window);
    expect(cueButton).toHaveAttribute("data-visible", "false");

    // Scrolling back up toward the Hero shows the cue again
    workspaceTop = 580;
    setScrollMetrics({ scrollHeight: 2400, innerHeight: 800, scrollY: 40 });
    fireEvent.scroll(window);
    expect(cueButton).toHaveAttribute("data-visible", "true");

    rafSpy.mockRestore();
  });

  it("stays hidden when the entire page fits within the viewport", () => {
    setScrollMetrics({ scrollHeight: 680, innerHeight: 700, scrollY: 0 });
    render(<ScrollDownCue hidden={false} onScrollNext={vi.fn()} />);

    expect(
      screen.queryByRole("button", { name: /scroll down for more content/i }),
    ).not.toBeInTheDocument();
    const cueButton = screen.getByTestId("scroll-down-cue");
    expect(cueButton).toHaveAttribute("data-visible", "false");
  });
});
