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
