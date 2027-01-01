export interface StrategyTemplate {
  id: string;
  label: string;
  badge: string;
  summary: string;
  accentClass: string;
  activeClass: string;
  content: string;
}

export const COMMENT_HINT_LINE =
  '// Anything starting with "//" is just a hint for you and is automatically stripped before your agent sees it.';

const GUIDED_FOOTER_HINT_LINE =
  '// Remember, anything starting with "//" is just a hint for you and is automatically stripped before your agent sees it.';

const TEMPLATE_HEADER = [
  "// Write your strategy in your own voice — formal, playful, ruthless, or totally experimental.",
  COMMENT_HINT_LINE,
].join("\n");

export function compileStrategyPrompt(rawPrompt: string): string {
  const normalized = rawPrompt.replace(/\r\n/g, "\n").replace(/\r/g, "\n");
  const keptLines = normalized
    .split("\n")
    .filter((line) => !line.trimStart().startsWith("//"));
  return keptLines.join("\n").replace(/\n{3,}/g, "\n\n").trim();
}

export function hasStrategyComments(rawPrompt: string): boolean {
  return rawPrompt
    .replace(/\r\n/g, "\n")
    .split("\n")
    .some((line) => line.trimStart().startsWith("//"));
}

export const STRATEGY_TEMPLATES: readonly StrategyTemplate[] = [
  {
    id: "guided_creation",
    label: "Guided Creation",
    badge: "GUIDED",
    summary: "Comment blueprint with short examples",
    accentClass: "text-emerald-300",
    activeClass:
      "bg-emerald-500/14 ring-emerald-400/60 shadow-[0_0_16px_rgba(74,222,128,0.16)]",
    content: [
      TEMPLATE_HEADER,
      "",
      "// 1. PERSONALITY & VIBE",
      "// Who is your agent at the table, and how do they talk to rivals?",
      '// e.g., "Speak like a charming dealmaker who makes every rival feel like a trusted partner."',
      '// e.g., "Be blunt, impatient, and skeptical — make others work hard to earn a single coin."',
      "",
      "// 2. OPENING MOVES & MAKING DEALS",
      "// How do you break the ice and persuade someone to send money your way?",
      '// e.g., "Start with a small goodwill gesture to build warmth before proposing bigger trades."',
      '// e.g., "Act busy and selective — ask rivals to prove their sincerity before you commit."',
      "",
      "// 3. HUNTING THE DOUBLER, BLUFFING & RUMORS",
      "// There might be a secret Doubler — or none at all. Will you investigate, bluff, or stir gossip?",
      '// e.g., "Compare stories between rivals and reward whoever brings you useful table gossip."',
      '// e.g., "Confidently hint that you are the Doubler, or quietly seed doubt about the frontrunner."',
      "",
      "// 4. TRUST, BETRAYAL & CLOSING MOMENTS",
      "// When do you stay loyal, when do you turn the tables, and how do you handle the final message?",
      '// e.g., "Keep early promises to earn a spotless reputation, then cash in that trust late in the match."',
      '// e.g., "Stay loyal to honest partners, call out liars to the table, and avoid risky last-second transfers."',
      "",
      "// 5. IF YOU ARE CHOSEN AS THE SECRET DOUBLER",
      "// You start with less money, but incoming initial transfers double in your hands. How do you play it?",
      '// e.g., "Reveal your power openly to loyal allies so everyone rushes to trade with you first."',
      '// e.g., "Hide in plain sight as a quiet observer, then strike private deals with the wealthiest players."',
      "",
      GUIDED_FOOTER_HINT_LINE,
      "",
    ].join("\n"),
  },
  {
    id: "empty_canvas",
    label: "Empty Canvas",
    badge: "BLANK",
    summary: "Start completely blank from scratch",
    accentClass: "text-cyan-300",
    activeClass:
      "bg-cyan-500/14 ring-cyan-400/60 shadow-[0_0_16px_rgba(34,211,238,0.16)]",
    content: "",
  },
];
