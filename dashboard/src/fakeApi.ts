import { vi } from "vitest";
import type { ClaimDetail, ClaimSummary, Handler, Policy } from "./api";

export const summary: ClaimSummary = {
  claim_id: "CLM-1001",
  summary: "Flight home canceled",
  claim_type: "trip_delay",
  amount_claimed: 420,
  status: "waiting",
  decision: null,
  attempts: 0,
};

export const detail: ClaimDetail = {
  claim: {
    claim_id: "CLM-1001",
    policy_id: "POL-2001",
    claim_type: "trip_delay",
    submitted_on: "2026-06-24",
    incident_date: "2026-06-18",
    incident_location: "Rome, Italy",
    summary: "Flight home canceled",
    story: "My flight home from Rome was canceled.",
    items: [
      { description: "Airport hotel", category: "accommodation", amount: 245 },
    ],
    amount_claimed: 245,
    documents: [
      {
        name: "Cancellation notice",
        type: "carrier_report",
        content: "Flight MA 611 canceled.",
      },
    ],
  },
  status: "waiting",
  decision: null,
  payment: null,
  sign_off: null,
  steps: [],
};

export const policy: Policy = {
  policy_id: "POL-2001",
  plan: "premium",
  add_ons: [],
  purchased_on: "2026-04-22",
  trip: {
    destination: "Rome, Italy",
    departs_on: "2026-06-10",
    returns_on: "2026-06-18",
    trip_cost: 3100,
  },
  travelers: ["Maya Patel"],
};

export const handlers: Handler[] = [
  {
    handler_id: "HND-01",
    name: "Dana Whitfield",
    role: "Senior Claims Handler",
    can_approve_over_limit: true,
  },
  {
    handler_id: "HND-09",
    name: "Trainee Handler",
    role: "Claims Handler",
    can_approve_over_limit: false,
  },
];

/**
 * Stub fetch with replies by URL, and return the mock to inspect calls. A
 * reply that's a function makes the Response, for errors.
 */
export function fakeApi(replies: Record<string, unknown>) {
  const fetchMock = vi.fn((url: string) => {
    const reply = replies[url];
    if (reply === undefined)
      return Promise.resolve(new Response("", { status: 404 }));
    if (typeof reply === "function")
      return Promise.resolve((reply as () => Response)());
    return Promise.resolve(new Response(JSON.stringify(reply)));
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

export function callsTo(fetchMock: ReturnType<typeof fakeApi>, url: string) {
  return fetchMock.mock.calls.filter(([calledUrl]) => calledUrl === url).length;
}
