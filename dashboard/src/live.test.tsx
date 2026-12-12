import {
  act,
  cleanup,
  fireEvent,
  render,
  renderHook,
  screen,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ClaimDetail, ClaimSummary } from "./api";
import { App } from "./App";
import { callsTo, detail, fakeApi, handlers, policy, summary } from "./fakeApi";
import {
  claimDelay,
  FAST_MS,
  IDLE_MS,
  queueDelay,
  usePolling,
} from "./usePolling";

let hidden = false;

beforeEach(() => {
  hidden = false;
  Object.defineProperty(document, "hidden", {
    configurable: true,
    get: () => hidden,
  });
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

async function wait(milliseconds: number): Promise<void> {
  await act(() => vi.advanceTimersByTimeAsync(milliseconds));
}

function pollQueue(claims: ClaimSummary[]) {
  vi.useFakeTimers();
  const fetchMock = fakeApi({ "/api/claims": claims });
  renderHook(() => usePolling("/api/claims", queueDelay));
  return () => callsTo(fetchMock, "/api/claims");
}

describe("queue polling", () => {
  it("polls the claims every 2 seconds while a run is going", async () => {
    vi.useFakeTimers();
    const fetchMock = fakeApi({
      "/api/claims": [summary],
      "/api/runs/latest": {
        run_id: 1,
        started_at: "2026-12-11T14:05:09+00:00",
        cap: 5,
        todos: [],
        summary: null,
        finished_at: null,
      },
    });
    render(<App />);
    await wait(0);
    const before = callsTo(fetchMock, "/api/claims");
    await wait(FAST_MS);
    expect(callsTo(fetchMock, "/api/claims")).toBe(before + 1);
  });

  it("polls every 2 seconds while a claim is in progress", async () => {
    const calls = pollQueue([{ ...summary, status: "in_progress" }]);
    await wait(0);
    expect(calls()).toBe(1);
    await wait(FAST_MS);
    expect(calls()).toBe(2);
    await wait(FAST_MS);
    expect(calls()).toBe(3);
  });

  it("polls every 30 seconds when idle", async () => {
    const calls = pollQueue([summary]);
    await wait(0);
    await wait(FAST_MS);
    expect(calls()).toBe(1);
    await wait(IDLE_MS - FAST_MS);
    expect(calls()).toBe(2);
  });

  it("doesn't fetch while the tab is hidden, and fetches when it's shown", async () => {
    const calls = pollQueue([summary]);
    await wait(0);
    hidden = true;
    await wait(IDLE_MS * 3);
    expect(calls()).toBe(1);
    hidden = false;
    act(() => {
      document.dispatchEvent(new Event("visibilitychange"));
    });
    await wait(0);
    expect(calls()).toBe(2);
  });

  it("keeps trying after the backend fails", async () => {
    vi.useFakeTimers();
    const fetchMock = fakeApi({
      "/api/claims": () => new Response("", { status: 502 }),
    });
    renderHook(() => usePolling("/api/claims", queueDelay));
    await wait(0);
    await wait(IDLE_MS);
    expect(callsTo(fetchMock, "/api/claims")).toBe(2);
  });
});

describe("claim polling", () => {
  it("is fast in progress, slow while waiting, and stops once decided", () => {
    expect(claimDelay({ ...detail, status: "in_progress" })).toBe(FAST_MS);
    expect(claimDelay({ ...detail, status: "waiting" })).toBe(IDLE_MS);
    expect(claimDelay({ ...detail, status: "decided" })).toBeNull();
  });

  it("shows new steps as the agent works, then stops", async () => {
    vi.useFakeTimers();
    const working: ClaimDetail = { ...detail, status: "in_progress" };
    const replies: Record<string, unknown> = {
      "/api/claims/CLM-1001": working,
      "/api/policies/POL-2001": policy,
    };
    const fetchMock = fakeApi(replies);
    window.location.hash = "#/claims/CLM-1001";
    render(<App />);
    await wait(0);
    replies["/api/claims/CLM-1001"] = {
      ...working,
      status: "decided",
      steps: [{ at: "2026-12-08T14:05:09+00:00", text: "Called get_claim" }],
    };
    await wait(FAST_MS);
    expect(screen.getByText("Called get_claim")).toBeDefined();
    await wait(IDLE_MS * 2);
    expect(callsTo(fetchMock, "/api/claims/CLM-1001")).toBe(2);
  });
});

describe("sign-off", () => {
  const held: ClaimDetail = {
    ...detail,
    status: "waiting_for_sign_off",
    decision: {
      decision: "approve",
      payout: 1200,
      reason: "Covered by the wording.",
      policy_section: "Section 5, Baggage",
    },
  };

  function renderHeldClaim(signOffReply: unknown) {
    const fetchMock = fakeApi({
      "/api/claims/CLM-1001": held,
      "/api/policies/POL-2001": policy,
      "/api/handlers": handlers,
      "/api/claims/CLM-1001/sign-off": signOffReply,
    });
    window.location.hash = "#/claims/CLM-1001";
    render(<App />);
    return fetchMock;
  }

  async function signOffAsDana(): Promise<void> {
    await screen.findByRole("option", { name: "Dana Whitfield" });
    fireEvent.change(screen.getByLabelText("Handler"), {
      target: { value: "HND-01" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign off payment" }));
  }

  it("offers only handlers who can sign off, and reloads after signing off", async () => {
    const fetchMock = renderHeldClaim({ ...held, status: "decided" });
    await signOffAsDana();
    expect(
      screen.queryByRole("option", { name: "Trainee Handler" }),
    ).toBeNull();
    await vi.waitFor(() => {
      expect(callsTo(fetchMock, "/api/claims/CLM-1001")).toBe(2);
    });
    const [, init] = fetchMock.mock.calls.find(
      ([url]) => url === "/api/claims/CLM-1001/sign-off",
    ) as unknown as [string, RequestInit];
    expect(init.body).toBe(JSON.stringify({ handler_id: "HND-01" }));
  });

  it("shows why a sign-off was refused", async () => {
    renderHeldClaim(
      () =>
        new Response(JSON.stringify({ detail: "Not allowed" }), {
          status: 403,
        }),
    );
    await signOffAsDana();
    expect((await screen.findByRole("alert")).textContent).toBe("Not allowed");
  });
});
