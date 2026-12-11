import type { CSSProperties } from "react";

interface SpriteSpec {
  primary: string;
  accent: string;
  eye: string;
  rows: readonly string[];
}

const SPRITES: Record<string, SpriteSpec> = {
  cipher_skull: {
    primary: "#4ade80",
    accent: "#166534",
    eye: "#070b09",
    rows: [
      "..####..",
      ".######.",
      "##o##o##",
      "########",
      ".##++##.",
      "..####..",
      "..#..#..",
      "........",
    ],
  },
  neon_fox: {
    primary: "#f59e0b",
    accent: "#fde68a",
    eye: "#070b09",
    rows: [
      "#......#",
      "##....##",
      "########",
      "#o####o#",
      ".######.",
      ".##++##.",
      "..#++#..",
      "...##...",
    ],
  },
  ghost_node: {
    primary: "#22d3ee",
    accent: "#a5f3fc",
    eye: "#070b09",
    rows: [
      "..####..",
      ".######.",
      "##o##o##",
      "##+##+##",
      "########",
      "########",
      "#.##.##.",
      "#..##..#",
    ],
  },
  chrome_owl: {
    primary: "#86efac",
    accent: "#22c55e",
    eye: "#f59e0b",
    rows: [
      "#......#",
      "##+##+##",
      "#o####o#",
      "##+##+##",
      ".######.",
      ".#++++#.",
      "..####..",
      "..#..#..",
    ],
  },
  byte_viper: {
    primary: "#22c55e",
    accent: "#ef4444",
    eye: "#fef08a",
    rows: [
      "..####..",
      ".######.",
      "#o####o#",
      "########",
      ".##++##.",
      "..#..#..",
      ".##..##.",
      "##....##",
    ],
  },
  vector_cat: {
    primary: "#34d399",
    accent: "#a7f3d0",
    eye: "#070b09",
    rows: [
      "#......#",
      "##....##",
      "########",
      "#o####o#",
      "+######+",
      ".##++##.",
      "..####..",
      "........",
    ],
  },
  data_raven: {
    primary: "#38bdf8",
    accent: "#f59e0b",
    eye: "#070b09",
    rows: [
      "...###..",
      "..#####.",
      ".##o###+",
      ".#####++",
      "..#####.",
      ".######.",
      ".##..##.",
      "........",
    ],
  },
  pulse_bot: {
    primary: "#4ade80",
    accent: "#22d3ee",
    eye: "#070b09",
    rows: [
      "...++...",
      "...##...",
      ".######.",
      "#++++++#",
      "#o#++#o#",
      "########",
      ".##..##.",
      ".##..##.",
    ],
  },
  prism_eye: {
    primary: "#22d3ee",
    accent: "#4ade80",
    eye: "#070b09",
    rows: [
      "...##...",
      "..####..",
      ".##++##.",
      "##+oo+##",
      "##+oo+##",
      ".##++##.",
      "..####..",
      "...##...",
    ],
  },
  glitch_wolf: {
    primary: "#a3e635",
    accent: "#22c55e",
    eye: "#ef4444",
    rows: [
      "#......#",
      "##.##.##",
      "########",
      "#o####o#",
      "########",
      ".##++##.",
      "..#..#..",
      "...++...",
    ],
  },
  circuit_spider: {
    primary: "#ef4444",
    accent: "#f59e0b",
    eye: "#fef08a",
    rows: [
      "#..##..#",
      ".#.##.#.",
      "..####..",
      "##o##o##",
      ".######.",
      "#.#++#.#",
      "#..##..#",
      "........",
    ],
  },
  voxel_knight: {
    primary: "#94a3b8",
    accent: "#4ade80",
    eye: "#070b09",
    rows: [
      "..++++..",
      ".######.",
      "########",
      "#o++++o#",
      "###++###",
      ".##++##.",
      ".######.",
      "..####..",
    ],
  },
  matrix_mantis: {
    primary: "#4ade80",
    accent: "#bef264",
    eye: "#070b09",
    rows: [
      "#......#",
      ".#....#.",
      "..####..",
      "#o####o#",
      ".######.",
      "..#++#..",
      ".#.##.#.",
      "#......#",
    ],
  },
  kernel_ghost: {
    primary: "#a78bfa",
    accent: "#4ade80",
    eye: "#070b09",
    rows: [
      "...##...",
      "..####..",
      ".######.",
      "##o++o##",
      "########",
      ".######.",
      ".#.##.#.",
      ".#....#.",
    ],
  },
  signal_hawk: {
    primary: "#fbbf24",
    accent: "#22c55e",
    eye: "#070b09",
    rows: [
      "#..++..#",
      "##.##.##",
      "###oo###",
      ".######.",
      "..####..",
      "...++...",
      "..#..#..",
      "........",
    ],
  },
  binary_crown: {
    primary: "#facc15",
    accent: "#4ade80",
    eye: "#22d3ee",
    rows: [
      "........",
      "#..##..#",
      "##+##+##",
      "########",
      "#o####o#",
      "########",
      ".++++++.",
      "........",
    ],
  },
};

export const ALL_PIXEL_ICON_IDS = Object.keys(SPRITES);

interface AgentIconProps {
  iconId: string;
  size?: number;
  className?: string;
  label?: string;
}

export function AgentIcon({ iconId, size = 28, className, label }: AgentIconProps) {
  const sprite = SPRITES[iconId] ?? SPRITES.pulse_bot!;
  const style: CSSProperties = { width: size, height: size };

  return (
    <svg
      viewBox="0 0 8 8"
      width={size}
      height={size}
      style={style}
      shapeRendering="crispEdges"
      className={className}
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
    >
      <rect width="8" height="8" fill="#09110d" rx="0.6" />
      {sprite.rows.map((row, y) =>
        Array.from(row).map((ch, x) => {
          if (ch === ".") {
            return null;
          }
          const fill = ch === "#" ? sprite.primary : ch === "+" ? sprite.accent : sprite.eye;
          return <rect key={`${x}-${y}`} x={x} y={y} width={1} height={1} fill={fill} />;
        }),
      )}
    </svg>
  );
}
