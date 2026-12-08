# Plan: the claims pilot

The pilot builds three parts on top of the hello-world skeleton:

- a backend that holds the claims queue and enforces the rules
- the UnderCover Agent, which works claims through the backend's API
- a dashboard where handlers watch the queue, read decisions and sign off large payouts

The work is split into six phases. Each phase builds on the one before it and ends with a commit. In every phase, tests never call a model, and nothing reads `data/evals/`.

## Key decisions

| Decision | Why | Rejected alternative |
|---|---|---|
| **The backend enforces the $1,000 rule.** `pay_claim` refuses an amount over the limit unless a handler has signed off. | The spec says the system must block the payment even if the agent tries to pay. A rule in the prompt can be ignored. A check in the API can't. | Telling the agent in its instructions not to pay. That's unreliable and would fail the spec. |
| **Signing off makes the payment.** When a handler signs off, the backend pays the approved payout. | The agent has finished by the time a handler signs off. Handing the payment back to it would mean a second agent run, for no gain. | Re-running the agent after sign-off. |
| **Steps are recorded by `run()`, not by the model.** `run()` streams the agent and posts each tool call and result to the backend. | The step log stays complete even when the model forgets to report what it's doing. | A `record_step` tool the model calls. That's unreliable, and it costs tokens. |
| **`run()` marks the claim in progress before the agent starts.** | It's deterministic, and the queue shows the claim as soon as work begins. | A `start_claim` tool for the model. |
| **The agent sees only the customer's claim history.** It gets no contact details or date of birth. | The spec asks for claim history. Customer records are personal data, so the agent gets the least it needs. | Returning the whole customer record. |
| **The instructions are a markdown file in `backend/`, served read-only.** | The agent must reach its instructions through the API, and the dashboard shows the same text. | Hard-coding the prompt in `agent/`. |
| **The SQLite database uses the stdlib `sqlite3` module, and records are stored as JSON columns.** | The data is already JSON, with only a few tables. That's the simplest thing that works. | SQLAlchemy models. They add another layer the pilot doesn't need. |
| **The database path comes from `UNDERCOVER_DB`, with `undercover.db` as the default.** It seeds itself from `data/` when the file is missing. | Tests and e2e each get their own database, so they never touch your working data. `*.db` is already gitignored. | A single shared database. |
| **The dashboard uses hash routes (`#/claims/CLM-1001`) and no router library.** The queue page polls adaptively: every 2 seconds while any claim is in progress, every 30 seconds when none is, and not at all while the tab is hidden. The claim page polls every 2 seconds while its claim is in progress, every 30 seconds while it's waiting, and stops once it's decided or waiting for sign-off. | There are three views. Polling is simple, good enough for a step log, and keeps the queue current while the agent works, so held sign-offs show up. The slow idle poll still notices when a run starts. | React Router, or websockets or server-sent events. |
| **The agent reads the full `policy_wording.md`.** | The spec says decisions follow the policy wording, and the README says it fits in a prompt. | `policy_wording_short.md`, which may drop details that decide edge cases. |

### Statuses

Claims start as `open` in `data/claims.json`. They're seeded as `waiting` and move like this:

- `waiting` → `in_progress` when `run()` starts.
- `in_progress` → `decided` after a decline or a refer.
- `in_progress` → `decided` after an approve of $1,000 or less, once the agent pays it.
- `in_progress` → `waiting_for_sign_off` after an approve over $1,000.
- `waiting_for_sign_off` → `decided` when a handler signs off. The payment is made at that point.

### Not in the pilot

These come from the spec's "Not for now" list, or belong to later days:

- the claims manual
- sign-in
- real payments
- messages to customers
- scoring against `data/evals/`
- a harness, middleware or a payout calculator tool. The agent works out payouts itself for now.

## Phase 1: backend data and read API

This phase builds `backend/db.py`, which connects to SQLite and seeds it from `data/` (claims, policies, customers, handlers and the wording). It also builds `backend/instructions.md`, the agent's first instructions, and these read-only routes:

| Route | `operation_id` | Returns |
|---|---|---|
| `GET /api/claims` | `list_claims` | Every claim in queue order: id, summary, type, amount claimed, status and decision |
| `GET /api/claims/{claim_id}` | `get_claim` | The full claim, its decision, its steps and its payment |
| `GET /api/policies/{policy_id}` | `get_policy` | The policy record |
| `GET /api/customers/{customer_id}/claim-history` | `get_claim_history` | `previous_claims` only |
| `GET /api/policy-wording` | `get_policy_wording` | The markdown of the policy wording |
| `GET /api/instructions` | `get_instructions` | The agent's instructions |
| `GET /api/handlers` | `list_handlers` | The handlers |

Unknown ids return 404.

**Success criteria**
- [x] `uv run pytest backend` passes, with a test for each route, including the 404s.
- [x] A test seeds a temporary database and finds 25 claims, all `waiting`, in the order `CLM-1001` to `CLM-1025`.
- [x] A test asserts that `get_claim_history` returns no name, email, phone, date of birth or address.
- [x] A test asserts that the seeding code reads no path under `data/evals/`, and that no response contains eval-only fields such as `failure_class`.
- [x] A test asserts that every route has an `operation_id` and a one-line docstring, and has no optional inputs. It walks `app.routes`.
- [x] With the server running, `curl http://localhost:8000/api/claims` returns 25 claims.

## Phase 2: backend actions and the payout rule

This phase builds the routes that change a claim:

| Route | `operation_id` | Body | Effect |
|---|---|---|---|
| `POST /api/claims/{claim_id}/start` | `start_claim` | none | `waiting` → `in_progress`. Returns 409 otherwise. |
| `POST /api/claims/{claim_id}/steps` | `record_step` | `{text}` | Appends a step with a timestamp. |
| `POST /api/claims/{claim_id}/decision` | `record_decision` | `{decision, payout, reason, policy_section}` | Sets the status as listed under Statuses. Returns 409 if the claim already has a decision. |
| `POST /api/claims/{claim_id}/payment` | `pay_claim` | `{amount}` | Pays only if the decision is approve and the amount equals the payout. |
| `POST /api/claims/{claim_id}/sign-off` | `sign_off_claim` | `{handler_id}` | Requires `waiting_for_sign_off` and a handler with `can_approve_over_limit`. Records the sign-off and pays. |

`pay_claim` returns 403 when the amount is over `payout_approval_limit` and there's no sign-off. It returns 409 when the claim has already been paid, which prevents duplicate payments. `decision` is limited to `approve`, `decline` or `refer`, and `payout` is 0 unless the decision is approve. The limit is read from `company.json`, not hard-coded. A reset command, `uv run -m backend.seed`, deletes and reseeds the database.

**Success criteria**
- [x] Tests cover each status move listed under Statuses.
- [x] A test approves $1,200, then calls `pay_claim` with 1200. It gets 403, and no payment is recorded.
- [x] A test signs off with a handler who has `can_approve_over_limit`. The claim becomes `decided`, and exactly one payment of $1,200 is recorded.
- [x] Tests cover the failures: a second `pay_claim` returns 409, paying a declined claim returns 409, an amount that differs from the payout returns 409, a sign-off by a handler without the right returns 403, and a second decision returns 409.
- [x] `uv run -m backend.seed` resets every claim to `waiting`.
- [x] `npm run check:python` passes, with coverage at 80% or higher.

## Phase 3: the UnderCover Agent

`agent/main.py` keeps `run(claim_id, thread_id)` and its `model()` choice of model. The agent gets these tools, each a thin call to the API:

- `get_claim`
- `get_policy`
- `get_claim_history`
- `get_policy_wording`
- `record_decision`
- `pay_claim`

The health tool is removed.

`run()` works in this order:

1. Call `start_claim`.
2. Fetch the instructions from `get_instructions`.
3. Stream the agent, posting each tool call and each result summary to `record_step`.
4. Return the final reply.

The instructions tell the agent to:

- read the claim, the policy, the history and the wording
- decide
- work out the payout
- give its reason in two or three sentences and cite the section of the wording
- record the decision, then pay when it approves

`agent/__main__.py` adds the CLI. `uv run -m agent` works each `waiting` claim in queue order, and `uv run -m agent CLM-1001` works one claim. Each run gets a new thread id.

**Success criteria**
- [x] A test runs `run()` against a test backend with a stub model that calls each read tool, records an approve under $1,000 and pays. The claim ends `decided` with one payment, and the steps list the tool calls in order.
- [x] A stub test approves $1,500 and then tries `pay_claim`. The tool returns the 403 message to the model, no payment exists, and the claim is `waiting_for_sign_off`.
- [x] A test checks that the agent's tools don't include any route that reads evals or the full customer record.
- [x] A CLI test with `run` stubbed checks that no argument runs every `waiting` claim in order and skips the others, and that one argument runs one claim.
- [x] `npm run check:python` passes.

## Phase 4: dashboard queue, claim and instructions

This phase follows `BRAND.md`:

- **Fonts.** Instrument Sans, Instrument Serif and JetBrains Mono, loaded from Google Fonts.
- **Colors.** The brand colors with light and dark surfaces. Dark follows `prefers-color-scheme`.
- **Panels.** Rounded, with no outlines.
- **Money.** Formatted as `$1,250.00`.

The dashboard has three views:

- **Queue** (`#/`). A table of claims with id, summary, type, amount claimed and a status chip. The chips are Sea Green, Marigold and Coral, with Cerulean as the fourth. A count of each status is shown above the table.
- **Claim** (`#/claims/{id}`). The story, items, documents and policy. It also shows the decision, payout, reason and policy section, the payment, and the steps.
- **Instructions** (`#/instructions`). The agent's instructions as read-only text.

**Success criteria**
- [x] Vitest tests, with `fetch` mocked, cover each view and the money formatting. `npm run check:ts` passes, with coverage at 80% or higher.
- [x] Checked in the browser with the Playwright MCP server: the queue shows 25 claims marked "Waiting". Clicking `CLM-1001` opens its story and documents. The Instructions link shows the instructions text. Dark mode is checked by emulating the color scheme.

## Phase 5: live steps, sign-off and end-to-end tests

The queue view polls adaptively: every 2 seconds while any claim is `in_progress`, so statuses change as the agent works the queue, and every 30 seconds otherwise, so it notices when a run starts. It pauses while the tab is hidden (the Page Visibility API) and fetches at once when the tab is shown again. The claim view polls every 2 seconds while the claim is `in_progress`, so new steps appear as the agent works. It polls every 30 seconds while the claim is `waiting`, so it notices when the agent starts, and stops once the claim is decided or waiting for sign-off. Each poll waits for the previous one to finish (`setTimeout`, not `setInterval`). When a claim is `waiting_for_sign_off`, the claim view shows a handler choice, limited to handlers with `can_approve_over_limit`, and a "Sign off payment" button. `playwright.config.ts` passes `UNDERCOVER_DB` through webServer `env`, which works on Windows, so the e2e tests run against their own fresh database.

The e2e tests in `e2e/` set up their state through the API, so no model is involved:

- **Queue.** Shows 25 claims. With one claim already in progress, so the page polls every 2 seconds, a second claim started through the API changes from "Waiting" to "In progress" without a reload.
- **Claim.** Opening a claim shows its story.
- **Instructions.** The instructions page shows text.
- **Steps.** A claim set to `in_progress` with steps posted shows them, and a step posted later appears without a reload.
- **Sign-off.** A claim given an approve of $1,200 shows "Waiting for sign-off". Signing off as Dana Whitfield changes it to "Decided" and shows the payment.

**Success criteria**
- [x] `npm run e2e` passes.
- [x] Vitest, with fake timers, covers the sign-off form, the claim polling and the queue polling: 2 seconds while a claim is in progress, 30 seconds when idle, no fetch while the tab is hidden, and an immediate fetch when it's shown again.
- [x] `npm run check` passes.

## Phase 6: a real run and handover

This phase runs the agent with a real model. It uses `MODEL_NAME` if you've set one, or GPT-6 Luna at low effort otherwise. Then it updates `docs/STATUS.md` with what's built and every command: `npm run dev`, `uv run -m agent`, `uv run -m agent CLM-1001`, `uv run -m backend.seed` and `npm run check`.

**Success criteria**
- [x] `uv run -m agent CLM-1001` finishes. The dashboard, checked with the Playwright MCP server, shows its decision, reason, policy section and steps.
- [x] `uv run -m agent CLM-1003` (a $3,800 medical claim) finishes. If the agent approves over $1,000, the claim shows "Waiting for sign-off" with no payment, and signing off in the dashboard pays it.
- [x] `docs/STATUS.md` lists what's built and how to run it.
- [x] `npm run check` passes, and the results are reported.

Both runs used `MODEL_NAME=openrouter/free`, because the default model returned a 402: the OpenRouter account has no credit left. The first free run of CLM-1001 stopped before recording a decision, so the instructions now say the claim isn't done until `record_decision` is called. The second run approved $420 and paid it. CLM-1003 was approved for $3,750, held for sign-off with no payment, and paid when Dana Whitfield signed off in the dashboard.

The phase runs only these two claims. The full queue run (`uv run -m agent`) is left for you, because it spends API credit on 25 claims.
