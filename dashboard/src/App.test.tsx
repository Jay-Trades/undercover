import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";
import { detail, fakeApi, policy, summary } from "./fakeApi";
import { label, money, time } from "./format";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

describe("format", () => {
  it("formats money in US dollars", () => {
    expect(money(1250)).toBe("$1,250.00");
    expect(money(0)).toBe("$0.00");
  });

  it("turns codes into labels and timestamps into times", () => {
    expect(label("trip_delay")).toBe("Trip delay");
    expect(time("2026-12-08T14:05:09+00:00")).toBe("14:05:09");
  });
});

describe("queue", () => {
  it("lists the claims with their status and counts", async () => {
    fakeApi({
      "/api/claims": [
        summary,
        { ...summary, claim_id: "CLM-1002", status: "decided" },
      ],
    });
    render(<App />);
    expect(await screen.findByText("CLM-1002")).toBeDefined();
    expect(screen.getAllByText("Waiting")).toHaveLength(2);
    expect(screen.getAllByText("$420.00")).toHaveLength(2);
    expect(screen.getAllByText("Trip delay")).toHaveLength(2);
  });
});

describe("claim", () => {
  it("shows the claim, its documents and policy", async () => {
    fakeApi({
      "/api/claims/CLM-1001": detail,
      "/api/policies/POL-2001": policy,
    });
    window.location.hash = "#/claims/CLM-1001";
    render(<App />);
    expect(await screen.findByText(detail.claim.story)).toBeDefined();
    expect(screen.getByText("Flight MA 611 canceled.")).toBeDefined();
    expect(screen.getByText("No decision yet.")).toBeDefined();
    expect(
      screen.getByText("The agent hasn't worked this claim yet."),
    ).toBeDefined();
    expect(await screen.findByText("Maya Patel")).toBeDefined();
  });

  it("shows the decision, payment and steps", async () => {
    fakeApi({
      "/api/claims/CLM-1001": {
        ...detail,
        status: "decided",
        decision: {
          decision: "approve",
          payout: 1200,
          reason: "Covered by the wording.",
          policy_section: "Section 3, Trip Delay",
        },
        payment: { amount: 1200, paid_at: "2026-12-08T14:05:09+00:00" },
        sign_off: {
          handler_id: "HND-01",
          handler_name: "Dana Whitfield",
          signed_at: "2026-12-08T14:05:09+00:00",
        },
        steps: [{ at: "2026-12-08T14:05:09+00:00", text: "Called get_claim" }],
      },
      "/api/policies/POL-2001": { ...policy, add_ons: ["electronics_plus"] },
    });
    window.location.hash = "#/claims/CLM-1001";
    render(<App />);
    expect(await screen.findByText("Covered by the wording.")).toBeDefined();
    expect(screen.getByText("Paid $1,200.00 on 2026-12-08")).toBeDefined();
    expect(screen.getByText("Dana Whitfield")).toBeDefined();
    expect(screen.getByText("Called get_claim")).toBeDefined();
    expect(await screen.findByText("Electronics plus")).toBeDefined();
  });
});

describe("instructions", () => {
  it("shows the agent's instructions", async () => {
    fakeApi({
      "/api/instructions/queue": { text: "Run the queue." },
      "/api/instructions/claim": { text: "Work a claim." },
    });
    window.location.hash = "#/instructions";
    render(<App />);
    expect(await screen.findByText("Run the queue.")).toBeDefined();
    expect(await screen.findByText("Work a claim.")).toBeDefined();
    expect(screen.getByText("Running the queue")).toBeDefined();
    expect(screen.getByText("Working a claim")).toBeDefined();
  });
});

describe("navigation", () => {
  it("follows the hash", async () => {
    fakeApi({
      "/api/claims": [summary],
      "/api/instructions/queue": { text: "The instructions" },
    });
    render(<App />);
    expect(await screen.findByText("Claims queue")).toBeDefined();
    act(() => {
      window.location.hash = "#/instructions";
      window.dispatchEvent(new HashChangeEvent("hashchange"));
    });
    expect(await screen.findByText("The instructions")).toBeDefined();
  });
});
