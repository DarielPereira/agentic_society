import { useEffect, useRef, useState } from "react";

export interface PixelPoint {
  x: number;
  y: number;
  yNorm: number;
}

export interface MorphParticle {
  srcX: number;
  srcY: number;
  dstX: number;
  dstY: number;
  srcYNorm: number;
  dstYNorm: number;
  arcX: number;
  arcY: number;
  delay: number;
  spark: boolean;
}

export interface InterpolatedPixel {
  x: number;
  y: number;
  r: number;
  g: number;
  b: number;
  alpha: number;
  scale: number;
}

interface PixelMorphHeadlineProps {
  friendlyText: string;
  evilText: string;
  progress: number;
  className?: string;
}

const PAD_X = 28;
const PAD_Y = 26;
const MAX_STAGGER = 0.24;

function hash01(index: number, salt: number): number {
  const value = Math.sin((index + 1) * 12.9898 + (salt + 1) * 78.233) * 43758.5453123;
  return value - Math.floor(value);
}

function clamp01(value: number): number {
  return Math.min(1, Math.max(0, value));
}

function lerp(a: number, b: number, t: number): number {
  return a + (b - a) * t;
}

export function pairPixelGrids(
  srcPoints: PixelPoint[],
  dstPoints: PixelPoint[],
  spanWidth: number,
): MorphParticle[] {
  if (srcPoints.length === 0 || dstPoints.length === 0) {
    return [];
  }

  const width = Math.max(1, spanWidth);
  const sortedSrc = srcPoints
    .map((pt, i) => ({
      pt,
      key: pt.x * 0.35 + hash01(i, 1) * width * 0.65,
    }))
    .sort((a, b) => a.key - b.key)
    .map((item) => item.pt);

  const sortedDst = dstPoints
    .map((pt, i) => ({
      pt,
      key: pt.x * 0.35 + hash01(i, 2) * width * 0.65,
    }))
    .sort((a, b) => a.key - b.key)
    .map((item) => item.pt);

  const count = Math.max(sortedSrc.length, sortedDst.length);
  const particles: MorphParticle[] = new Array(count);

  for (let i = 0; i < count; i += 1) {
    const src = sortedSrc[Math.floor((i * sortedSrc.length) / count)]!;
    const dst = sortedDst[Math.floor((i * sortedDst.length) / count)]!;
    particles[i] = {
      srcX: src.x,
      srcY: src.y,
      dstX: dst.x,
      dstY: dst.y,
      srcYNorm: src.yNorm,
      dstYNorm: dst.yNorm,
      arcX: (hash01(i, 3) - 0.5) * 2 * 34,
      arcY: (hash01(i, 4) - 0.5) * 2 * 24,
      delay: hash01(i, 5) * MAX_STAGGER,
      spark: hash01(i, 6) > 0.78,
    };
  }

  return particles;
}

export function interpolatePixelParticle(
  particle: MorphParticle,
  progress: number,
): InterpolatedPixel {
  const t = clamp01(progress);
  const localT = clamp01((t - particle.delay) / (1 - MAX_STAGGER));
  const eased = localT * localT * (3 - 2 * localT);
  const midFlight = Math.sin(Math.PI * eased);

  // Subtle pixel reorganization arc: zero at t=0 and t=1, peaks mid-scroll
  const x = lerp(particle.srcX, particle.dstX, eased) + particle.arcX * midFlight;
  const y = lerp(particle.srcY, particle.dstY, eased) + particle.arcY * midFlight;

  // Friendly vertical gradient (mint-white top -> emerald bottom)
  const srcR = lerp(245, 110, particle.srcYNorm);
  const srcG = lerp(255, 231, particle.srcYNorm);
  const srcB = lerp(248, 160, particle.srcYNorm);

  // Evil vertical gradient (rose-white top -> crimson red bottom)
  const dstR = lerp(255, 226, particle.dstYNorm);
  const dstG = lerp(224, 38, particle.dstYNorm);
  const dstB = lerp(230, 50, particle.dstYNorm);

  // Pixels start igniting red as soon as they detach
  const colorT = clamp01(eased * 1.15);
  let r = lerp(srcR, dstR, colorT);
  let g = lerp(srcG, dstG, colorT);
  let b = lerp(srcB, dstB, colorT);

  // Mid-flight red-hot pixel flash for sparks
  if (particle.spark && midFlight > 0.01) {
    r = Math.min(255, r + 48 * midFlight);
    g = Math.max(24, g - 28 * midFlight);
    b = Math.max(30, b - 18 * midFlight);
  }

  return {
    x,
    y,
    r: Math.round(r),
    g: Math.round(g),
    b: Math.round(b),
    alpha: 0.92 + 0.08 * (1 - midFlight),
    scale: particle.spark ? 1 + 0.18 * midFlight : 1 - 0.1 * midFlight,
  };
}

function wrapCanvasLines(
  ctx: CanvasRenderingContext2D,
  text: string,
  maxWidth: number,
): string[] {
  const words = text.split(/\s+/).filter(Boolean);
  if (words.length <= 1) {
    return [text];
  }
  const lines: string[] = [];
  let current = words[0]!;
  for (let i = 1; i < words.length; i += 1) {
    const candidate = `${current} ${words[i]}`;
    if (ctx.measureText(candidate).width <= maxWidth) {
      current = candidate;
    } else {
      lines.push(current);
      current = words[i]!;
    }
  }
  lines.push(current);
  return lines;
}

function sampleTextPixels(
  text: string,
  canvasWidth: number,
  canvasHeight: number,
  boxWidth: number,
  font: string,
  letterSpacing: string,
  lineHeightPx: number,
  step: number,
): PixelPoint[] {
  const offscreen = document.createElement("canvas");
  offscreen.width = canvasWidth;
  offscreen.height = canvasHeight;
  const ctx = offscreen.getContext("2d", { willReadFrequently: true });
  if (!ctx) {
    return [];
  }

  ctx.clearRect(0, 0, canvasWidth, canvasHeight);
  ctx.font = font;
  const ctxWithSpacing = ctx as CanvasRenderingContext2D & { letterSpacing?: string };
  if (letterSpacing && letterSpacing !== "normal" && "letterSpacing" in ctxWithSpacing) {
    ctxWithSpacing.letterSpacing = letterSpacing;
  }
  ctx.fillStyle = "#ffffff";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";

  const lines = wrapCanvasLines(ctx, text, boxWidth + 4);
  const totalHeight = lines.length * lineHeightPx;
  const startY = canvasHeight / 2 - totalHeight / 2 + lineHeightPx / 2;

  lines.forEach((line, idx) => {
    ctx.fillText(line, canvasWidth / 2, startY + idx * lineHeightPx);
  });

  const image = ctx.getImageData(0, 0, canvasWidth, canvasHeight);
  const { data, width, height } = image;
  const raw: Array<{ x: number; y: number }> = [];
  let minY = height;
  let maxY = 0;

  for (let y = 0; y < height; y += step) {
    for (let x = 0; x < width; x += step) {
      const alpha = data[(y * width + x) * 4 + 3] ?? 0;
      if (alpha >= 96) {
        raw.push({ x, y });
        if (y < minY) minY = y;
        if (y > maxY) maxY = y;
      }
    }
  }

  const yRange = Math.max(1, maxY - minY);
  return raw.map((pt) => ({
    x: pt.x,
    y: pt.y,
    yNorm: clamp01((pt.y - minY) / yRange),
  }));
}

export function PixelMorphHeadline({
  friendlyText,
  evilText,
  progress,
  className = "",
}: PixelMorphHeadlineProps) {
  const containerRef = useRef<HTMLSpanElement | null>(null);
  const friendlyRef = useRef<HTMLSpanElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const particlesRef = useRef<MorphParticle[]>([]);
  const metricsRef = useRef({ width: 0, height: 0, step: 3 });
  const [canvasReady, setCanvasReady] = useState(false);
  const [reducedMotion, setReducedMotion] = useState(false);

  useEffect(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
      return;
    }
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    const sync = () => setReducedMotion(media.matches);
    sync();
    media.addEventListener?.("change", sync);
    return () => media.removeEventListener?.("change", sync);
  }, []);

  useEffect(() => {
    if (typeof window === "undefined" || reducedMotion) {
      setCanvasReady(false);
      return;
    }

    let cancelled = false;

    const rebuildParticles = () => {
      if (cancelled) return;
      const container = containerRef.current;
      const friendly = friendlyRef.current;
      const canvas = canvasRef.current;
      if (!container || !friendly || !canvas) return;

      const rect = container.getBoundingClientRect();
      if (rect.width < 20 || rect.height < 12) {
        return;
      }

      const ctx = canvas.getContext("2d");
      if (!ctx) {
        setCanvasReady(false);
        return;
      }

      const cssWidth = Math.ceil(rect.width + PAD_X * 2);
      const cssHeight = Math.ceil(rect.height + PAD_Y * 2);
      const dpr = Math.min(window.devicePixelRatio || 1, 2);

      canvas.width = Math.ceil(cssWidth * dpr);
      canvas.height = Math.ceil(cssHeight * dpr);

      const style = window.getComputedStyle(friendly);
      const fontSize = parseFloat(style.fontSize) || 40;
      const lineHeightPx =
        Number.isFinite(parseFloat(style.lineHeight)) && style.lineHeight !== "normal"
          ? parseFloat(style.lineHeight)
          : fontSize * 1.1;
      const font = `${style.fontWeight || "400"} ${fontSize}px ${style.fontFamily || '"Silkscreen", monospace'}`;
      const step = rect.width >= 420 ? 3 : 2;

      const srcPixels = sampleTextPixels(
        friendlyText,
        cssWidth,
        cssHeight,
        rect.width,
        font,
        style.letterSpacing || "normal",
        lineHeightPx,
        step,
      );
      const dstPixels = sampleTextPixels(
        evilText,
        cssWidth,
        cssHeight,
        rect.width,
        font,
        style.letterSpacing || "normal",
        lineHeightPx,
        step,
      );

      const paired = pairPixelGrids(srcPixels, dstPixels, rect.width);
      particlesRef.current = paired;
      metricsRef.current = { width: cssWidth, height: cssHeight, step };
      setCanvasReady(paired.length > 0);
    };

    rebuildParticles();

    if (document.fonts?.ready) {
      void document.fonts.ready.then(() => {
        if (!cancelled) {
          rebuildParticles();
        }
      });
    }

    let resizeObserver: ResizeObserver | null = null;
    if (typeof ResizeObserver !== "undefined" && containerRef.current) {
      resizeObserver = new ResizeObserver(() => rebuildParticles());
      resizeObserver.observe(containerRef.current);
    } else {
      window.addEventListener("resize", rebuildParticles);
    }

    return () => {
      cancelled = true;
      resizeObserver?.disconnect();
      window.removeEventListener("resize", rebuildParticles);
    };
  }, [friendlyText, evilText, reducedMotion]);

  const clampedProgress = clamp01(progress);
  const isMorphing = canvasReady && !reducedMotion && clampedProgress > 0.01 && clampedProgress < 0.99;

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !isMorphing) {
      return;
    }
    const ctx = canvas.getContext("2d");
    if (!ctx) {
      return;
    }

    const { width, height, step } = metricsRef.current;
    if (width <= 0 || height <= 0) {
      return;
    }

    const dpr = canvas.width / width;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, width, height);

    const particles = particlesRef.current;
    const baseSize = Math.max(1.8, step - 0.5);

    for (let i = 0; i < particles.length; i += 1) {
      const p = interpolatePixelParticle(particles[i]!, clampedProgress);
      const size = Math.max(1.5, baseSize * p.scale);
      ctx.fillStyle = `rgba(${p.r}, ${p.g}, ${p.b}, ${p.alpha.toFixed(2)})`;
      ctx.fillRect(Math.round(p.x), Math.round(p.y), size, size);
    }
  }, [clampedProgress, isMorphing]);

  const friendlyOpacity = isMorphing ? 0 : clampedProgress < 0.5 ? 1 : 0;
  const evilOpacity = isMorphing ? 0 : clampedProgress >= 0.5 ? 1 : 0;
  const canvasGlow =
    clampedProgress < 0.35
      ? "drop-shadow(0 0 18px rgba(74, 222, 128, 0.38))"
      : "drop-shadow(0 0 22px rgba(239, 68, 68, 0.55))";

  return (
    <span ref={containerRef} className="relative grid place-items-center">
      <span
        ref={friendlyRef}
        data-testid="hero-promise-friendly"
        className={`font-pixel mx-brand-glow col-start-1 row-start-1 bg-gradient-to-b from-white via-emerald-50 to-emerald-300/90 bg-clip-text text-transparent ${className}`}
        style={{ opacity: friendlyOpacity }}
      >
        {friendlyText}
      </span>
      <span
        aria-hidden="true"
        data-testid="hero-promise-evil"
        className={`font-pixel mx-brand-glow-evil pointer-events-none col-start-1 row-start-1 bg-gradient-to-b from-rose-100 via-red-400 to-red-600 bg-clip-text text-transparent ${className}`}
        style={{ opacity: evilOpacity }}
      >
        {evilText}
      </span>
      <canvas
        ref={canvasRef}
        aria-hidden="true"
        data-testid="hero-promise-canvas"
        className="pointer-events-none absolute"
        style={{
          left: -PAD_X,
          top: -PAD_Y,
          width: `calc(100% + ${PAD_X * 2}px)`,
          height: `calc(100% + ${PAD_Y * 2}px)`,
          opacity: isMorphing ? 1 : 0,
          filter: canvasGlow,
        }}
      />
    </span>
  );
}
