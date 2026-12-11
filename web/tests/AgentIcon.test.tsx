import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { AgentIcon, ALL_PIXEL_ICON_IDS } from "../src/components/AgentIcon";
import { MatrixDialog } from "../src/components/MatrixDialog";

describe("AgentIcon", () => {
  it("renders crisp SVG pixel art for all 16 curated icon IDs and unknown fallback", () => {
    expect(ALL_PIXEL_ICON_IDS).toHaveLength(16);
    for (const iconId of ALL_PIXEL_ICON_IDS) {
      const { container, unmount } = render(<AgentIcon iconId={iconId} size={32} />);
      const svg = container.querySelector("svg");
      expect(svg).not.toBeNull();
      expect(svg?.querySelectorAll("rect").length).toBeGreaterThanOrEqual(4);
      unmount();
    }

    const { container } = render(<AgentIcon iconId="unknown_future_icon" size={24} />);
    expect(container.querySelector("svg")).not.toBeNull();
  });
});

describe("MatrixDialog", () => {
  it("uses native dialog element with accessible title and invokes onClose", () => {
    const onClose = vi.fn();
    render(
      <MatrixDialog open={true} title="ARENA RULES" onClose={onClose}>
        <p>Rules body</p>
      </MatrixDialog>,
    );

    const heading = screen.getByRole("heading", { name: "ARENA RULES" });
    expect(heading).toBeInTheDocument();
    expect(screen.getByText("Rules body")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /close/i }));
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});
