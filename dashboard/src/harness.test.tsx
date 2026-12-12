import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Run } from "./api";
import { App } from "./App";
import { detail, fakeApi, policy, summary } from "./fakeApi";
import { FAST_MS, IDLE_MS, runDelay } from "./usePolling";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

const run: Run = {
  run_id: 1,
  started_at: "2026-12-11T14:05:09+00:00",
  cap: 5,
  todos: [
    { text: "Work CLM-1001", status: "completed" },
    { text: "Work CLM-1002", status: "in_progress" },
    { text: "Work CLM-1003", status: "pending" },
    { text: "Work CLM-1004", status: "needs_handler" },
  ],
  summary: null,
  finished_at: null,
};

function showQueue(latestRun: Run | undefined) {
  fakeApi({
    "/api/claims": [
      summary,
      { ...summary, claim_id: "CLM-1004", status: "needs_handler" },
    ],
    "/api/runs/latest": latestRun,
  });
  render(<App />);
}

describe("the run on the queue page", () => {
  it("says when there are no runs", async () => {
    showQueue(undefined);
    expect(await screen.findByText("No runs yet.")).toBeDefined();
  });

  it("shows the to-do list of a run in progress", async () => {
    showQueue(run);
    expect(await screen.findByText("Current run")).toBeDefined();
    expect(screen.getByText(/capped at 5 claims/)).toBeDefined();
    expect(screen.getByText("Work CLM-1002")).toBeDefined();
    expect(screen.getByText("Done")).toBeDefined();
    expect(screen.getByText("To do")).toBeDefined();
    expect(await screen.findAllByText("Left for a handler")).toHaveLength(3);
  });

  it("shows a run that is still planning", async () => {
    showQueue({ ...run, todos: [], cap: null });
    expect(
      await screen.findByText("The agent is planning its to-do list."),
    ).toBeDefined();
    expect(screen.getByText(/no cap/)).toBeDefined();
  });

  it("shows the summary once the run has finished", async () => {
    showQueue({
      ...run,
      summary: "Four claims worked.",
      finished_at: "2026-12-11T14:15:00+00:00",
    });
    expect(await screen.findByText("Last run")).toBeDefined();
    expect(screen.getByText("Four claims worked.")).toBeDefined();
  });

  it("polls fast while a run is going and slowly after", () => {
    expect(runDelay(run)).toBe(FAST_MS);
    expect(runDelay({ ...run, finished_at: "2026-12-11T14:15:00+00:00" })).toBe(
      IDLE_MS,
    );
  });
});

describe("a claim worked by the harness", () => {
  it("lists what the agent read and why it was left for a handler", async () => {
    fakeApi({
      "/api/claims/CLM-1001": {
        ...detail,
        status: "needs_handler",
        steps: [
          {
            at: "2026-12-11T14:05:09+00:00",
            text: "Read claims manual 9: Repeat claims",
          },
          {
            at: "2026-12-11T14:05:10+00:00",
            text: "Called get_policy(policy_id=POL-2001)",
          },
          {
            at: "2026-12-11T14:05:11+00:00",
            text: "Failed: Timed out. The claim is left for a handler.",
          },
        ],
      },
      "/api/policies/POL-2001": policy,
    });
    window.location.hash = "#/claims/CLM-1001";
    render(<App />);
    expect(await screen.findByText("What the agent read")).toBeDefined();
    expect(screen.getByText("claims manual 9: Repeat claims")).toBeDefined();
    expect(
      screen.getByText(/left for a handler\. Failed: Timed out\./),
    ).toBeDefined();
  });
});
