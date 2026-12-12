# Status

The pilot is built, following `docs/PLAN.md`. The harness is being built, following `docs/PLAN_HARNESS.md`.

## Harness so far

- Phases 1 and 2: the backend stores queue runs (`/api/runs`), serves the wording and the manual a section at a time (`/api/documents/{document}/sections`), and puts a failed claim back in the queue or leaves it for a handler (`/api/claims/{id}/release`, new status `needs_handler`). The instructions are split into `backend/instructions/claim.md` and `queue.md`. `agent/main.py` is now the claim agent, with `work_claim(claim_id)`, retry and call-limit middleware, and DeepSeek V4.1 Flash as the default model.
- Phase 3: `agent/queue_agent.py` is the queue agent. `run_queue(cap)` starts a run, plans a to-do list, hands each claim to `work_claim`, enforces the cap in code, checks for missed claims and saves the summary. `uv run -m agent` runs the whole queue, `uv run -m agent --cap 5` caps it, and `uv run -m agent CLM-1001` works one claim.
- Phase 4: the queue page shows the latest run's to-do list and summary, polling every 2 seconds while the run is going. Claims left for a handler get a Raspberry chip. The claim page lists what the agent read. The instructions page shows the queue and claim instructions.

## Built

- `backend/`: FastAPI on SQLite (`backend/db.py`). The database is `undercover.db`, or the path in `UNDERCOVER_DB`, and it's seeded from `data/` on first start. `data/evals/` is never read.
  - Read routes: the claims queue, a claim in full, policies, a customer's claim history (no personal details), the policy wording, the agent's instructions (`backend/instructions.md`) and the handlers.
  - Action routes: start a claim, record a step, record a decision, pay and sign off.
  - The rule: a payout over $1,000 (`payout_approval_limit` in `data/company.json`) is refused by `pay_claim`. Only a handler's sign-off pays it. A claim is paid at most once.
- `agent/`: `run(claim_id, thread_id)` marks the claim in progress, loads the instructions from the backend, and runs a LangChain agent with six tools: get the claim, the policy, the claim history and the policy wording, record the decision, and pay. Each tool call and result is logged to the claim's steps. It uses `MODEL_NAME`, or `openai/gpt-6-luna` at low effort.
- `dashboard/`: React with hash routes, styled to `docs/BRAND.md` in light and dark.
  - The queue (`#/`) with a count of each status. It polls every 2 seconds while a claim is in progress and every 30 seconds otherwise, and pauses in a hidden tab.
  - A claim in full (`#/claims/CLM-1001`): the story, items, documents, policy, decision, payment and the agent's steps. It polls while the claim is in progress or waiting. A claim waiting for sign-off has a form to sign off as a handler, which pays it.
  - The agent's instructions, read only (`#/instructions`).
- `e2e/`: Playwright tests of the queue, a claim, the instructions, live steps and sign-off. They run their own backend on port 8001 with a fresh database (`e2e/undercover-e2e.db`) and the dashboard on 5174, so they don't touch the dev database.

## Run it

- `npm run dev` starts the backend on port 8000 and the dashboard on http://localhost:5173.
- `uv run -m agent` works every waiting claim in queue order, and `uv run -m agent CLM-1001` works one claim. The backend must be running.
- `uv run -m backend.seed` resets the database from `data/`.
- `npm run check` runs every check.

## Known limits

- If the agent fails partway, the claim stays in progress. Reset it with `uv run -m backend.seed`, which resets every claim.
- Small free models sometimes stop before recording a decision. The instructions tell the agent the claim isn't done until it has.
- The pilot has only been run on CLM-1001 and CLM-1003, with `MODEL_NAME=openrouter/free`. The default model needs OpenRouter credit.
