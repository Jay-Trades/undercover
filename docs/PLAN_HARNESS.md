# Plan: the harness

This plan follows `docs/HARNESS.md`. The pilot's agent is one LangChain agent that `run()` points at one claim. The harness turns it into two agents:

- a **queue agent** that works the whole queue: it plans a to-do list, chooses the order, hands out claims and writes a summary
- a **claim agent** that works one claim from a clean start and reports back in one line

Both are built with LangChain's `create_agent` and its built-in middleware, which we already have. We don't add Deep Agents or any other agent framework (the brief says so). The work is split into five phases, each ending in a commit. In every phase, tests never call a model, and nothing reads `data/evals/`.

```mermaid
flowchart LR
    CLI["uv run -m agent --cap 5"] --> Q[queue agent]
    Q -- list_waiting_claims --> API[(backend API)]
    Q -- write_todos --> API
    Q -- "work_claim(id)" --> W[work_claim in code]
    W -- "fresh thread" --> C[claim agent]
    C -- "get_claim, get_policy, get_claim_history" --> API
    C -- "list_sections, read_section" --> API
    C -- "record_decision, pay_claim" --> API
    W -- "on failure: release" --> API
    W -- "one line" --> Q
    API --> D[dashboard]
```

## Key decisions

| Decision | Why | Rejected alternative |
|---|---|---|
| **The subagent is a plain tool, `work_claim(claim_id)`, that calls the claim agent in code.** It starts a new agent on a new thread, so each claim begins with an empty conversation, and it returns one line. | This is all a subagent is: a fresh agent behind a tool. Each claim's reading stays out of the queue agent's conversation, so the queue agent's cost per step stays flat as the run goes on. | Deep Agents' `task` tool. It's another framework, which the brief rules out. |
| **The cap is enforced in code, not in the prompt.** `work_claim` refuses once the run has started its cap of distinct claims. A retry of the same claim doesn't count again. | A trial on five claims must cost five claims, even if the model ignores its instructions. Same reasoning as the $1,000 rule in the pilot. | Telling the agent "work at most 5". |
| **The to-do list is our own `write_todos` tool that saves the list to the backend.** The run is stored in a new `runs` table, and the queue page reads the latest run. | The dashboard can only show what the backend holds. A tool that is a thin API call matches the other tools. | LangChain's `TodoListMiddleware`. It keeps the list inside the agent's state, so we'd have to copy it out of the stream anyway. |
| **Failure handling sits in `work_claim`.** If the claim agent raises, `work_claim` calls a new `release_claim` route and tells the queue agent what went wrong, so the run carries on. | This is the one place we can actually handle the error. Everything below it still raises as the code standards ask. | A try/except around each tool. |
| **`release_claim` decides what a failed claim becomes.** No decision yet: back to `waiting`, with `attempts` counted on the claim. On the second failure it becomes `needs_handler`. Already has a decision: never reset, it becomes `needs_handler`. | The backend already refuses a second decision and a second payment (409). Keeping the retry rule there too means no path in the agent can decide or pay a claim twice. | Counting attempts in the agent's memory, which is lost if the process restarts. |
| **Short outages are retried by middleware.** `ModelRetryMiddleware` retries provider errors and timeouts, `ToolRetryMiddleware` retries backend connection errors, and `ModelCallLimitMiddleware` stops a claim agent that loops. The model gets a 60 second timeout. | All built into LangChain already. A stopped or looping claim then fails cleanly into `release_claim`. | Hand-written retry loops. |
| **The missed-claim check is code that runs when the queue agent stops.** If claims are still waiting and the run is under its cap, `run_queue` sends the agent one more message naming them. It tries this at most twice, then finishes and says what's left in the summary. | "Did I miss one?" is a database query, so code answers it reliably. The agent still does the work. | Trusting the agent to check its own list. |
| **The manual and the wording are read by section.** Two tools: `list_sections(document)` gives the numbered headings, and `read_section(document, number)` gives one section. `document` is `policy_wording` or `claims_manual`. `get_policy_wording` is removed from the agent. | It's how a handler uses a manual: look at the contents, then read what applies. Each claim reads a few sections, not 24 KB of text. | Search over chunks with embeddings. Two short markdown files don't need it. |
| **What the agent read is shown from its steps.** A `read_section` call is logged as a step like `Read claims manual 9: Repeat claims`, and the claim page lists those steps under "What the agent read". | Steps are already recorded by `run()` for every tool call. One more table for the same facts isn't needed. | A separate `reads` table. |
| **Claims run one at a time.** | SQLite, a five-claim trial and readable logs. Parallel claim agents come with the swarm later in the course. | Running claim agents in parallel. |
| **`uv run -m agent CLM-1001` calls the claim agent directly.** | One named claim needs no planning, so it skips the queue agent and costs less. | Starting a queue run limited to one claim. |

### Statuses

A new status, `needs_handler` ("Left for a handler"), joins the four from the pilot:

- `in_progress` → `waiting` when a claim with no decision fails for the first time.
- `in_progress` → `needs_handler` when it fails a second time, or when it fails after its decision was recorded.

### The to-do list

Each item has a text and a status: `pending`, `in_progress`, `completed` or `needs_handler`, shown as To do, In progress, Done and Left for a handler.

### Not in this build

- Parallel claim agents, durable state and evaluations, which come on later days.
- Releasing claims left in progress when the whole process is killed (not a failed claim, but the program stopping). `uv run -m backend.seed` still resets them.

## Phase 1: backend for runs, documents, retries and instructions

New and changed routes:

| Route | `operation_id` | Body | Effect |
|---|---|---|---|
| `POST /api/runs` | `start_run` | `{cap}` | Creates a run and returns its `run_id`. |
| `PUT /api/runs/{run_id}/todos` | `write_todos` | `{todos}` | Replaces the run's to-do list. |
| `POST /api/runs/{run_id}/finish` | `finish_run` | `{summary}` | Records the summary and the finish time. |
| `GET /api/runs/latest` | `get_latest_run` | none | The latest run with its cap, to-do list and summary, or 404 if there are no runs. |
| `POST /api/claims/{claim_id}/release` | `release_claim` | `{reason}` | Applies the rules under Statuses and records the reason as a step. 409 unless the claim is `in_progress`. |
| `GET /api/documents/{document}/sections` | `list_sections` | none | The numbered headings of `policy_wording` or `claims_manual`. |
| `GET /api/documents/{document}/sections/{number}` | `read_section` | none | One section's text. 404 for an unknown section. |
| `GET /api/instructions/{agent}` | `get_instructions` | none | The instructions for `queue` or `claim`. Replaces `GET /api/instructions`. |

The schema gets a `runs` table (`run_id`, `started_at`, `cap`, `todos` JSON, `summary`, `finished_at`) and an `attempts` column on `claims`, default 0. A section is everything from its `## N.` heading to the next one. `GET /api/policy-wording` is removed, since nothing uses it once the agent reads by section. `backend/instructions.md` moves to `backend/instructions/claim.md`, and an empty `queue.md` is added (written in Phase 3).

**Success criteria**
- [x] Tests create a run, write a to-do list, finish it, and read it back from `get_latest_run`. `get_latest_run` returns 404 on a fresh database.
- [x] Tests for `release_claim`: the first failure of an undecided claim makes it `waiting` with `attempts` 1, and it can be started again. The second makes it `needs_handler`. A claim with a decision becomes `needs_handler` and keeps its decision. A `waiting` claim returns 409.
- [x] A `needs_handler` claim can't be started (409), and the payout tests from the pilot still pass, so nothing is decided or paid twice.
- [x] Tests list the sections of both documents (the manual has 14, the wording 12), read claims manual section 9 and find "third claim", and get 404 for section 99 and for an unknown document.
- [x] The existing test that walks `app.routes` passes for the new routes: an `operation_id`, a one-line docstring, no optional inputs.
- [x] `uv run -m backend.seed` resets `attempts` and removes every run.
- [x] `npm run check:python` passes.

Phases 1 and 2 were committed together: removing `GET /api/policy-wording` breaks the pilot agent's `get_policy_wording` tool, so the backend change only passes the checks once the agent reads by section.

## Phase 2: the claim agent

`agent/main.py` becomes the claim agent:

- Its tools are `get_claim`, `get_policy`, `get_claim_history`, `list_sections`, `read_section`, `record_decision` and `pay_claim`.
- Its middleware is `ModelRetryMiddleware`, `ToolRetryMiddleware` (for `httpx` connection errors and timeouts) and `ModelCallLimitMiddleware` with a run limit of 25 calls.
- The default model is `deepseek/deepseek-v4.1-flash` at low reasoning effort. `MODEL_NAME` still overrides it. (The default is already changed in your working tree, so the old model-name test fails now. This phase fixes the test.)
- `describe()` logs a `read_section` call as `Read <document> <number>: <heading>`.
- A new `work_claim(claim_id) -> str` runs the claim agent on a new thread and returns one line: the decision and payout, or what went wrong. If the agent raises, or stops without recording a decision, it calls `release_claim` with the reason and returns that line.

`backend/instructions/claim.md` is rewritten from the policy wording and the manual alone, never from `data/evals/`. It tells the agent to start from the contents of both documents, to read every section that bears on the claim (always manual section 9, Repeat claims, against the claim history), and to cite the wording section a decision rests on.

**Success criteria**
- [x] A stub-model test reads the claim, lists and reads two sections, approves under $1,000 and pays. The claim is `decided` with one payment, and its steps include `Read claims manual 9: Repeat claims`.
- [x] A stub test where the model raises partway: `work_claim` returns a line saying what went wrong, and the claim is `waiting` with `attempts` 1.
- [x] A stub test where the model stops without a decision: the claim goes back to `waiting`.
- [x] A stub test that hits the call limit: the claim is released, not left `in_progress`.
- [x] The tools test checks the new tool set, and that none of them reads evals or a full customer record.
- [x] The model test checks the new default and the `MODEL_NAME` override.
- [x] `npm run check:python` passes.

## Phase 3: the queue agent

`agent/queue.py` holds the queue agent and `run_queue(cap: int | None) -> str`:

1. Calls `start_run` with the cap.
2. Builds the queue agent with three tools: `list_waiting_claims` (id, summary, type, amount and attempts), `write_todos` (saves to this run) and `work_claim` (the Phase 2 function, with the cap check in front of it).
3. Streams the agent and prints each step, so you can follow the run in the terminal.
4. When it stops, runs the missed-claim check, at most twice.
5. Calls `finish_run` with the agent's final reply as the summary, and returns it.

`backend/instructions/queue.md` tells the agent to list the waiting claims, plan one to-do item per claim up to the cap, mark each item as it goes, try a failed claim once more later, and finish with a short summary for the handlers.

`agent/__main__.py`: `uv run -m agent` works the whole queue, `uv run -m agent --cap 5` caps the run, and `uv run -m agent CLM-1001` runs `work_claim` on one claim. It uses `argparse` from the standard library.

**Success criteria**
- [x] A stub test with a cap of 2 and 25 waiting claims: the stub asks for three claims, the third is refused, and 23 claims stay `waiting`.
- [x] A stub test where the first claim's agent raises: the run goes on to decide the next claim, and the failed claim is `waiting` again.
- [x] A stub test where a claim fails, is tried again and is decided the second time.
- [x] A stub test where a claim fails twice: it is `needs_handler`, and the run still finishes with a summary.
- [x] A stub test where the queue agent stops with a waiting claim inside its cap: `run_queue` sends the follow-up message naming it, and the claim gets worked.
- [x] A stub test where the to-do list written by the stub is what `get_latest_run` returns, and the summary is saved.
- [x] A CLI test with `run_queue` and `work_claim` stubbed checks the three ways to run it.
- [x] `npm run check:python` passes.

## Phase 4: dashboard

- **Queue** (`#/`): a "Current run" panel above the table, with the cap, each to-do item and its status, and the summary once the run has finished. It updates with the queue's polling. No run yet shows "No runs yet". The new status gets a count and a chip, "Left for a handler", in Raspberry (Coral is already the sign-off chip).
- **Claim** (`#/claims/{id}`): a "What the agent read" list, made from the steps that start with `Read `. A claim left for a handler shows the reason from its last step.
- **Instructions** (`#/instructions`): two panels, "Running the queue" and "Working a claim".

**Success criteria**
- [x] Vitest, with `fetch` mocked, covers the run panel (no run, in progress, finished), the new status, the reading list and both instruction panels. `npm run check:ts` passes with coverage at 80% or higher.
- [x] E2e: a run created and given a to-do list through the API shows on the queue page, and an item ticked off later changes without a reload.
- [x] E2e: a claim with `Read` steps shows them under "What the agent read".
- [x] E2e: the instructions page shows both sets of instructions.
- [x] `npm run check` passes.

## Phase 5: a real run and handover

Reseed, then run `uv run -m agent --cap 5` on the default model with the backend and dashboard running.

**Success criteria**
- [x] After `uv run -m backend.seed`, `uv run -m agent --cap 5` works five claims and finishes with a summary. Exactly 20 claims are still `waiting`.
- [x] Checked in the browser with the Playwright MCP server during the run: the to-do list fills in and items are ticked off. Afterwards each of the five claims shows its steps and what the agent read.
- [x] `docs/SPEC.md` moves the claims manual out of "Not for now". `docs/TECH_STACK.md` names the default model and the middleware. `docs/STATUS.md` describes the harness, the new commands and the known limits.
- [x] `docs/system_design.md` records the steps and the decisions above.
- [x] `npm run check` passes, and the results are reported.

The run on DeepSeek V4.1 Flash took about three minutes. The queue agent planned CLM-1001, CLM-1004, CLM-1013, CLM-1019 and CLM-1023, and worked them in that order: three approved ($420, $186 and $61, all paid), one declined, and CLM-1019 referred as the customer's third claim in 12 months, using manual section 9. No claim failed, so no retries were needed. The 20 other claims stayed `waiting`.

Two fixes came out of the run. The queue table polled every 30 seconds between claims, so it lagged behind the to-do list. It now polls every 2 seconds while a run is going. The summary was written in markdown, which the dashboard shows as raw text, so the queue instructions now ask for plain text.
