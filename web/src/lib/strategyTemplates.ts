export interface StrategyTemplate {
  id: string;
  label: string;
  badge: string;
  summary: string;
  accentClass: string;
  activeClass: string;
  content: string;
}

const TEMPLATE_HEADER = [
  "// GUIDE: Write your strategy in any structure or tone — these comments are only prompts to spark ideas.",
  '// Lines starting with "//" are automatically removed when compiling the prompt sent to your agent.',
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
      "// 1. CORE MINDSET & RISK APPETITE",
      "// Balance the 5% transfer fee, 50% idle decay on unspent initial funds, and $0.00 last-place elimination.",
      '// e.g., "Play aggressively to extract asymmetric deals and push weak rivals into last place."',
      '// e.g., "Build durable, fair coalitions first—avoid reckless bluffs unless behind in Round 2."',
      "",
      "// 2. OPENING MOVES & BARGAINING TERMS",
      "// How do you open negotiations: test transfers, proof demands, or asymmetric splits?",
      '// e.g., "Offer a small $50-$100 trust probe first, never risking big sums without reciprocation."',
      '// e.g., "Pressure counterparties to send first by pitching a bold 1.3x return on their deposit."',
      "",
      "// 3. DOUBLER DETECTION & GOSSIP",
      "// Remember: there may be 0 or 1 hidden Doubler (1/7 chance of none). How do you hunt or bluff?",
      '// e.g., "Ask every opponent who claimed Doubler and cross-check payouts before trusting claims."',
      '// e.g., "Bluff as the cash-strapped Doubler in Round 1, or plant rumors to isolate a rival."',
      "",
      "// 4. ALLIANCES, BETRAYAL & FINAL-STEP DISCIPLINE",
      "// Who earns loyalty, how do you punish defectors, and what is your FINAL STEP rule?",
      '// e.g., "Honor Round 1 deals to build reputation, then keep large Round 2 deposits on the FINAL STEP."',
      '// e.g., "Blacklist anyone who breaks a promise and never send funds on the FINAL STEP unless repaying a proven Doubler."',
      "",
      "// 5. IF YOU ARE ASSIGNED THE HIDDEN DOUBLER ROLE",
      "// You start with less capital ($400) but double incoming initial transfers. What is your playbook?",
      '// e.g., "Reveal early with transparent 60/40 splits to attract volume before rivals hoard."',
      '// e.g., "Stay undercover as a detective in Round 1, then pitch wealthy unspent targets in Round 2."',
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
