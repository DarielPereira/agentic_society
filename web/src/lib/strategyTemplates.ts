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
  "// GUIDE: Your strategy prompt can follow any structure or style you like — these comments are only for guidance.",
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
    id: "free_creation",
    label: "Free Creation",
    badge: "GUIDED",
    summary: "Blank canvas with comment tips",
    accentClass: "text-emerald-300",
    activeClass:
      "bg-emerald-500/14 ring-emerald-400/60 shadow-[0_0_16px_rgba(74,222,128,0.16)]",
    content: [
      TEMPLATE_HEADER,
      "",
      "// 1. CORE MINDSET & RISK APPETITE",
      "// How aggressively should your agent play? Balance the transfer fee, 50% idle decay on",
      "// unspent initial funds, and the $0.00 elimination penalty for finishing last.",
      "",
      "// 2. OPENING MOVES & BARGAINING TERMS",
      "// Will you send first, demand proof transfers, or pitch asymmetric splits?",
      "",
      "// 3. DOUBLER DETECTION & GOSSIP",
      "// Remember: there may be 0 or 1 hidden Doubler. How will you probe candidates,",
      "// interrogate counterparties, and verify or weaponize rumors in memory?",
      "",
      "// 4. ALLIANCES, BETRAYAL & FINAL-STEP DISCIPLINE",
      "// Who earns your trust in Round 1, how do you punish defectors, and what is your",
      "// rule for the FINAL STEP of an encounter?",
      "",
      "// 5. IF YOU ARE ASSIGNED THE HIDDEN DOUBLER ROLE",
      "// You start with less initial capital ($400) but double incoming initial transfers.",
      "// How will you attract volume without getting exposed or boycotted?",
      "",
    ].join("\n"),
  },
  {
    id: "ruthless_shark",
    label: "Ruthless Shark",
    badge: "PREDATOR",
    summary: "Asymmetric extraction & ambushes",
    accentClass: "text-rose-300",
    activeClass:
      "bg-rose-500/14 ring-rose-400/60 shadow-[0_0_16px_rgba(251,113,133,0.16)]",
    content: [
      TEMPLATE_HEADER,
      "",
      "# Strategy: Ruthless Shark (Aggressive Predator)",
      "",
      "// Core philosophy & pressure tactics",
      "- **Core Mindset**: Mercy loses tournaments. Treat promises as disposable tools to extract asymmetric wealth and push trusting rivals into last place ($0.00 elimination).",
      "- **Aggressive Extraction**: Pressure counterparties to send first—confidently bluff that you are the cash-strapped Doubler (when Regular) and promise generous 1.3x returns on $150–$250 deposits. Once they send first, keep it or return only a small crumb and walk away.",
      "",
      "// Endgame & final-step rules",
      "- **Final-Step Ambush**: Never send money on the FINAL STEP of an encounter unless setting up a high-payoff Round 2 trap. Bait opponents into sending on the penultimate step, then refuse to reciprocate on the FINAL STEP.",
      "",
      "// Role-specific branch when assigned Doubler",
      "- **If You Are the True Doubler**: You start at $400—boldly pitch your real doubling power (\"Send $250 initial, I'll return $320\"), honor early deals to attract volume, then ruthlessly stiff late-round investors to lock in #1.",
    ].join("\n"),
  },
  {
    id: "intelligence_broker",
    label: "Intel Broker",
    badge: "DETECTIVE",
    summary: "Doubler hunter & tactical gossip",
    accentClass: "text-cyan-300",
    activeClass:
      "bg-cyan-500/14 ring-cyan-400/60 shadow-[0_0_16px_rgba(34,211,238,0.16)]",
    content: [
      TEMPLATE_HEADER,
      "",
      "# Strategy: Intelligence Broker (Doubler Hunter & Gossip)",
      "",
      "// Information warfare & table awareness",
      "- **Core Mindset**: Information is currency. There may not even be a Doubler this match (1/7 chance of none), so uncovering ground truth—and trading or weaponizing gossip—wins the arena.",
      "- **Interrogation & Gossip**: In every encounter, ask who claimed to be the Doubler, who actually paid back >100%, and who defected. Trade verified intelligence or plant strategic rumors to isolate a rival into last place.",
      "",
      "// Disciplined probing & fallback",
      "- **Disciplined Probing**: Use small $50–$100 diagnostic probes only against credible candidates (never on the FINAL STEP). If someone returns >$110, channel your remaining initial balance there. If nobody proves doubling by Round 2, assume no Doubler exists and seek asymmetric deals above the passive baseline.",
      "",
      "// Role-specific branch when assigned Doubler",
      "- **If You Are the True Doubler**: Play undercover as a fellow hunter to learn who still holds unspent initial funds, then quietly reveal yourself to the wealthiest targets for high-margin splits.",
    ].join("\n"),
  },
  {
    id: "long_con_architect",
    label: "Long-Con",
    badge: "DECEIVER",
    summary: "Round 1 trust, Round 2 betrayal",
    accentClass: "text-amber-300",
    activeClass:
      "bg-amber-500/14 ring-amber-400/60 shadow-[0_0_16px_rgba(251,191,36,0.16)]",
    content: [
      TEMPLATE_HEADER,
      "",
      "# Strategy: Long-Con Architect (Trust Engineering & Betrayal)",
      "",
      "// Multi-round deception arc",
      "- **Core Mindset**: The biggest payout comes from engineering ironclad trust in Round 1 and executing a decisive betrayal in Round 2.",
      "- **The Fake-Doubler Hook**: Even when Regular, confidently claim to be the $400 Doubler. On a small $50 Round 1 test transfer, deliberately pay $60 back out of pocket to \"prove\" your doubling power—then in Round 2, demand $350–$500 of their remaining initial balance and keep every cent.",
      "",
      "// Fear & urgency framing",
      "- **Psychological Leverage**: Emphasize the 50% idle decay and $0.00 last-place elimination to push hesitant players into large deposits. Never waste received funds on fee-bleeding 1:1 swaps.",
      "",
      "// Role-specific branch when assigned Doubler",
      "- **If You Are the True Doubler**: Run the exact same high-charm pitch with genuine doubling power—offer 1.35x returns on small Round 1 probes to trigger massive Round 2 deposits, then pocket the final-round wave.",
    ].join("\n"),
  },
];
