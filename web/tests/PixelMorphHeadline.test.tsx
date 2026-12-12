import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import {
  PixelMorphHeadline,
  interpolatePixelParticle,
  pairPixelGrids,
  type PixelPoint,
} from "../src/components/PixelMorphHeadline";

describe("PixelMorphHeadline particle math", () => {
  it("pairs unequal pixel grids without dropping any source or target pixels", () => {
    const src: PixelPoint[] = [
      { x: 10, y: 10, yNorm: 0 },
      { x: 20, y: 20, yNorm: 0.5 },
      { x: 30, y: 30, yNorm: 1 },
    ];
    const dst: PixelPoint[] = [
      { x: 12, y: 10, yNorm: 0 },
      { x: 22, y: 18, yNorm: 0.3 },
      { x: 32, y: 24, yNorm: 0.7 },
      { x: 42, y: 30, yNorm: 1 },
      { x: 52, y: 12, yNorm: 0.1 },
    ];

    const particles = pairPixelGrids(src, dst, 200);
    expect(particles).toHaveLength(5);

    // Every destination coordinate must be covered exactly once
    const dstKeys = new Set(particles.map((p) => `${p.dstX},${p.dstY}`));
    expect(dstKeys.size).toBe(5);
  });

  it("lands cleanly on source at t=0, reorganizes + reddens at t=0.5, and locks onto target at t=1", () => {
    const [particle] = pairPixelGrids(
      [{ x: 10, y: 20, yNorm: 0.5 }],
      [{ x: 110, y: 24, yNorm: 0.5 }],
      200,
    );
    expect(particle).toBeDefined();

    const start = interpolatePixelParticle(particle!, 0);
    expect(start.x).toBeCloseTo(10, 4);
    expect(start.y).toBeCloseTo(20, 4);
    // Friendly emerald hue: green channel dominates red
    expect(start.g).toBeGreaterThan(start.r);

    const mid = interpolatePixelParticle(particle!, 0.5);
    // Mid-flight pixel is neither stuck at start nor at end
    expect(mid.x).not.toBeCloseTo(10, 1);
    expect(mid.x).not.toBeCloseTo(110, 1);

    const end = interpolatePixelParticle(particle!, 1);
    expect(end.x).toBeCloseTo(110, 4);
    expect(end.y).toBeCloseTo(24, 4);
    // Evil crimson hue: red channel dominates green
    expect(end.r).toBeGreaterThan(end.g);
  });
});

describe("PixelMorphHeadline component", () => {
  it("never overlaps friendly and evil DOM text across progress 0 -> 0.5 -> 1", () => {
    const { rerender } = render(
      <PixelMorphHeadline
        friendlyText="I'LL MAKE YOU RICH"
        evilText="YOU'LL MAKE ME RICH"
        progress={0}
      />,
    );

    const friendly = screen.getByTestId("hero-promise-friendly");
    const evil = screen.getByTestId("hero-promise-evil");
    const canvas = screen.getByTestId("hero-promise-canvas");

    expect(friendly).toHaveStyle({ opacity: "1" });
    expect(evil).toHaveStyle({ opacity: "0" });
    expect(canvas).toHaveStyle({ opacity: "0" });

    // Mid-transition (jsdom has no real 2D canvas by default -> fallback never overlaps both texts)
    rerender(
      <PixelMorphHeadline
        friendlyText="I'LL MAKE YOU RICH"
        evilText="YOU'LL MAKE ME RICH"
        progress={0.45}
      />,
    );
    const friendlyMidOp = Number(getComputedStyle(friendly).opacity);
    const evilMidOp = Number(getComputedStyle(evil).opacity);
    expect(friendlyMidOp > 0 && evilMidOp > 0).toBe(false);

    // End of scroll -> crisp evil DOM text visible, friendly & canvas hidden
    rerender(
      <PixelMorphHeadline
        friendlyText="I'LL MAKE YOU RICH"
        evilText="YOU'LL MAKE ME RICH"
        progress={1}
      />,
    );
    expect(friendly).toHaveStyle({ opacity: "0" });
    expect(evil).toHaveStyle({ opacity: "1" });
    expect(canvas).toHaveStyle({ opacity: "0" });
  });

  it("hides both DOM spans and activates pixel-morph canvas at intermediate progress when 2D canvas is available", () => {
    const fillRect = vi.fn();
    const clearRect = vi.fn();
    const fillText = vi.fn();
    const setTransform = vi.fn();

    const fakePixelData = new Uint8ClampedArray(64 * 24 * 4);
    // Light up several pixels so sampling produces particles
    for (let i = 0; i < fakePixelData.length; i += 4) {
      fakePixelData[i + 3] = 255;
    }

    const fakeCtx = {
      clearRect,
      fillRect,
      fillText,
      setTransform,
      measureText: () => ({ width: 40 }),
      getImageData: () => ({ data: fakePixelData, width: 64, height: 24 }),
      font: "",
      fillStyle: "",
      textAlign: "center",
      textBaseline: "middle",
      shadowColor: "",
      shadowBlur: 0,
    } as unknown as CanvasRenderingContext2D;

    const getContextSpy = vi
      .spyOn(HTMLCanvasElement.prototype, "getContext")
      .mockReturnValue(fakeCtx);
    const rectSpy = vi
      .spyOn(HTMLElement.prototype, "getBoundingClientRect")
      .mockReturnValue({
        width: 480,
        height: 56,
        top: 0,
        left: 0,
        right: 480,
        bottom: 56,
        x: 0,
        y: 0,
        toJSON: () => ({}),
      });

    try {
      const { rerender } = render(
        <PixelMorphHeadline
          friendlyText="I'LL MAKE YOU RICH"
          evilText="YOU'LL MAKE ME RICH"
          progress={0}
        />,
      );

      rerender(
        <PixelMorphHeadline
          friendlyText="I'LL MAKE YOU RICH"
          evilText="YOU'LL MAKE ME RICH"
          progress={0.5}
        />,
      );

      expect(screen.getByTestId("hero-promise-friendly")).toHaveStyle({ opacity: "0" });
      expect(screen.getByTestId("hero-promise-evil")).toHaveStyle({ opacity: "0" });
      expect(screen.getByTestId("hero-promise-canvas")).toHaveStyle({ opacity: "1" });
      expect(fillRect).toHaveBeenCalled();
    } finally {
      getContextSpy.mockRestore();
      rectSpy.mockRestore();
    }
  });
});
