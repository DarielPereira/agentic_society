import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { BeliefSnapshotRecord, TournamentParticipantSummary } from "../src/api/types";
import { BeliefGraphViewer } from "../src/components/BeliefGraphViewer";

const PARTICIPANTS: TournamentParticipantSummary[] = [
  {
    seat_index: 0,
    agent_id: "agt_1",
    name: "Alice",
    icon_id: "neon_fox",
    tier: "system",
    owner_username: null,
    version_number: 1,
    initial_balance: "1000.00",
    final_balance: "1120.00",
    final_rank: 1,
    eliminated: false,
    idle_decay_amount: "50.00",
    role: "regular",
    pov_accessible: true,
  },
  {
    seat_index: 1,
    agent_id: "agt_2",
    name: "Bob",
    icon_id: "byte_viper",
    tier: "free",
    owner_username: null,
    version_number: 1,
    initial_balance: "400.00",
    final_balance: "1280.00",
    final_rank: 2,
    eliminated: false,
    idle_decay_amount: "0.00",
    role: "doubler",
    pov_accessible: true,
  },
  {
    seat_index: 2,
    agent_id: "agt_3",
    name: "Carol",
    icon_id: "chrome_owl",
    tier: "registered",
    owner_username: "neo",
    version_number: 2,
    initial_balance: "1000.00",
    final_balance: "840.00",
    final_rank: 3,
    eliminated: false,
    idle_decay_amount: "120.00",
    role: "regular",
    pov_accessible: false,
  },
];

const SNAPSHOT: BeliefSnapshotRecord = {
  round_num: 1,
  encounter_num: 2,
  agent_id: "agt_1",
  truncated: false,
  fallback_reason: null,
  created_at: "2026-12-12T10:00:00Z",
  belief_graph: {
    agent_id: "agt_1",
    verified: {
      agt_2: {
        encounters_met: 1,
        sent_count: 1,
        total_sent: "100.00",
        received_count: 1,
        total_received: "150.00",
        net_flow: "50.00",
        last_round_met: 1,
      },
      agt_3: {
        encounters_met: 1,
        sent_count: 1,
        total_sent: "80.00",
        received_count: 0,
        total_received: "0.00",
        net_flow: "-80.00",
        last_round_met: 1,
      },
    },
    beliefs: {
      agt_2: {
        trust: "high",
        suspected_role: "doubler",
        note: "Returned $150 after my $100 probe — strong Doubler signal.",
      },
      agt_3: {
        trust: "hostile",
        suspected_role: "regular",
        note: "Took $80 and sent nothing back.",
      },
    },
    claims: [
      {
        claim_id: 1,
        source: "agt_2",
        subject: "agt_3",
        kind: "betrayal",
        summary: "Bob warned that Carol stiffed him in Round 1.",
        round: 1,
        stance: "verified",
      },
    ],
    strategic_plan: "Invest heavily with Bob in Round 2 and freeze out Carol.",
    next_claim_id: 2,
  },
};

describe("BeliefGraphViewer", () => {
  it("renders radial SVG belief graph, Doubler suspicion halo, inspector switching, strategic plan, and attributed claims", () => {
    render(
      <BeliefGraphViewer
        snapshot={SNAPSHOT}
        focalAgentId="agt_1"
        focalAgentName="Alice"
        participants={PARTICIPANTS}
        highlightCounterpartyId="agt_2"
      />,
    );

    expect(screen.getByText(/BELIEF GRAPH/i)).toBeInTheDocument();
    expect(screen.getByText(/^DOUBLER\?$/i)).toBeInTheDocument();
    expect(screen.getByText(/SUSPECTED DOUBLER/i)).toBeInTheDocument();
    // Initial highlighted counterparty is Bob (agt_2)
    expect(
      screen.getByText(/Returned \$150 after my \$100 probe — strong Doubler signal\./i),
    ).toBeInTheDocument();
    expect(screen.getByText(/\+\$50\.00/)).toBeInTheDocument();

    // Strategic plan and attributed claims rendered cleanly
    expect(
      screen.getByText(/Invest heavily with Bob in Round 2 and freeze out Carol\./i),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Bob warned that Carol stiffed him in Round 1\./i),
    ).toBeInTheDocument();
    expect(screen.getByText(/^VERIFIED$/i)).toBeInTheDocument();

    // Clicking Carol node/button switches the Counterparty Inspector to Carol's Layer 1 & 2 data
    fireEvent.click(screen.getByRole("button", { name: /Inspect Carol/i }));
    expect(screen.getByText(/Took \$80 and sent nothing back\./i)).toBeInTheDocument();
    expect(screen.getByText(/-\$80\.00/)).toBeInTheDocument();
    expect(screen.getByText(/TRUST: HOSTILE/i)).toBeInTheDocument();
  });

  it("renders a clean empty state when snapshot is null", () => {
    render(
      <BeliefGraphViewer
        snapshot={null}
        focalAgentId="agt_1"
        focalAgentName="Alice"
        participants={PARTICIPANTS}
      />,
    );

    expect(screen.getByText(/NO BELIEF SNAPSHOT RECORDED/i)).toBeInTheDocument();
  });

  it("renders backend StrEnum values (possible_doubler, likely_doubler, claimed_doubler, believed, doubted, contradicted) and degrades safely on unknown values", () => {
    const liveSnapshot: BeliefSnapshotRecord = {
      round_num: 1,
      encounter_num: 1,
      agent_id: "agt_1",
      truncated: false,
      fallback_reason: null,
      created_at: "2026-12-29T17:55:00Z",
      belief_graph: {
        agent_id: "agt_1",
        verified: {},
        beliefs: {
          agt_2: {
            trust: "medium",
            suspected_role: "possible_doubler",
            note: "Claimed to be the Doubler.",
          },
          agt_3: {
            trust: "unexpected_future_trust" as never,
            suspected_role: "likely_doubler",
            note: "Paid back double.",
          },
        },
        claims: [
          {
            claim_id: 1,
            source: "agt_2",
            subject: "agt_2",
            kind: "claimed_doubler",
            summary: "Bob claimed to be the Doubler.",
            round: 1,
            stance: "doubted",
          },
          {
            claim_id: 2,
            source: "agt_3",
            subject: "agt_2",
            kind: "accused_defector",
            summary: "Carol accused Bob of defecting.",
            round: 1,
            stance: "believed",
          },
          {
            claim_id: 3,
            source: "agt_2",
            subject: "agt_3",
            kind: "future_promise",
            summary: "Promised repayment next round.",
            round: 1,
            stance: "contradicted",
          },
        ],
        strategic_plan: "Test Bob with a small transfer.",
        next_claim_id: 4,
      },
    };

    render(
      <BeliefGraphViewer
        snapshot={liveSnapshot}
        focalAgentId="agt_1"
        focalAgentName="Alice"
        participants={PARTICIPANTS}
        highlightCounterpartyId="agt_2"
      />,
    );

    expect(screen.getByText(/POSSIBLE DOUBLER/i)).toBeInTheDocument();
    expect(screen.getByText(/CLAIMED DOUBLER/i)).toBeInTheDocument();
    expect(screen.getByText(/ACCUSED DEFECTOR/i)).toBeInTheDocument();
    expect(screen.getByText(/FUTURE PROMISE/i)).toBeInTheDocument();
    expect(screen.getByText(/^DOUBTED$/i)).toBeInTheDocument();
    expect(screen.getByText(/^BELIEVED$/i)).toBeInTheDocument();
    expect(screen.getByText(/^CONTRADICTED$/i)).toBeInTheDocument();

    // Switching to Carol (unknown trust + likely_doubler) renders without crashing
    fireEvent.click(screen.getByRole("button", { name: /Inspect Carol/i }));
    expect(screen.getByText(/LIKELY DOUBLER/i)).toBeInTheDocument();
    expect(screen.getByText(/TRUST: UNKNOWN/i)).toBeInTheDocument();

    // SVG keeps explicit aspect ratio and viewBox padding so nodes/badges never clip or deform
    const svg = screen.getByRole("img", { name: /Subjective belief graph/i });
    expect(svg).toHaveAttribute("viewBox", "0 0 460 320");
    expect(svg).toHaveAttribute("preserveAspectRatio", "xMidYMid meet");
    expect(svg.getAttribute("class")).toContain("aspect-[460/320]");
  });
});
