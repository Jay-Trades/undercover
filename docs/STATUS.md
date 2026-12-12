# Status

The pilot is built, following `docs/PLAN.md`, and the harness on top of it, following `docs/PLAN_HARNESS.md`.

## Built

- `backend/`: FastAPI on SQLite (`backend/db.py`). `backend/main.py` only builds the app; each part of the API is its own router module. The database is `undercover.db`, or the path in `UNDERCOVER_DB`, and it's seeded from `data/` on first start. `data/evals/` is never read.
  - Claims (`backend/claims.py`): the claims queue (with each claim's attempts) and a claim in full.
  - Records (`backend/records.py`): policies, a customer's claim history (no personal details) and the handlers.
  - Documents (`backend/documents.py`): the policy wording and the claims manual, as a list of numbered sections and one section at a time (`/api/documents/{policy_wording|claims_manual}/sections[/{number}]`), and the agents' instructions (`/api/instructions/{queue|claim}`, from `backend/instructions/`).
  - Runs (`backend/runs.py`): start a queue run with an optional cap, replace its to-do list, finish it with a summary, and get the latest run.
  - Claim actions (`backend/claims.py`): start a claim, record a step, record a decision, pay, sign off, and release a claim that failed. A first failure before a decision puts the claim back in the queue. A second failure, or a failure after a decision, leaves it for a handler (`needs_handler`).
  - The rule: a payout over $1,000 (`payout_approval_limit` in `data/company.json`) is refused by `pay_claim`. Only a handler's sign-off pays it. A claim is decided and paid at most once.
- `agent/`: two LangChain agents, one job per module: `backend_client.py` (the backend client), `llm.py` (the model and retry middleware), `steps.py` (runs an agent and turns its messages into log steps), `claim_tools.py` and `queue_tools.py` (each agent's tools), `claim_agent.py` and `queue_agent.py` (each agent's loop), and `__main__.py` (the command line). Imports go one way: command line, then agents, then tools, then `backend_client.py`, `llm.py` and `steps.py`.
  - The claim agent (`agent/claim_agent.py`, tools in `agent/claim_tools.py`): `work_claim(claim_id)` starts the claim and runs a fresh agent with seven tools (the claim, the policy, the claim history, list and read sections, record the decision, pay). Each tool call and result is logged to the claim's steps, and each section read is logged as `Read <document> <number>: <heading>`. Middleware retries the model and the backend through short outages and stops the agent after 25 model calls. If the agent fails or stops without finishing, the claim is released. It returns one line.
  - The queue agent (`agent/queue_agent.py`, tools in `agent/queue_tools.py`): `run_queue(cap)` starts a run, and the agent lists the waiting claims, writes a to-do list, hands each claim to `work_claim` and writes a summary. The cap is enforced in code. When the agent stops, code checks for waiting claims it missed within its cap and sends it back, at most twice.
  - Both use `MODEL_NAME`, or `deepseek/deepseek-v4.1-flash` at low effort.
- `dashboard/`: React with hash routes, styled to `docs/BRAND.md` in light and dark.
  - The queue (`#/`): the latest run's to-do list and summary, a count of each status, and the claims. It polls every 2 seconds while a run is going or a claim is in progress, every 30 seconds otherwise, and pauses in a hidden tab.
  - A claim in full (`#/claims/CLM-1001`, panels in `ClaimPanels.tsx`): the story, items, documents, policy, decision, payment, what the agent read and its steps. A claim left for a handler says why. A claim waiting for sign-off has a form to sign off as a handler, which pays it.
  - The agent's instructions, read only (`#/instructions`): running the queue and working a claim.
- `e2e/`: Playwright tests of the queue, a claim, the instructions, live steps, sign-off, the run's to-do list and what the agent read. They run their own backend on port 8001 with a fresh database (`e2e/undercover-e2e.db`) and the dashboard on 5174.

## Run it

- `npm run dev` starts the backend on port 8000 and the dashboard on http://localhost:5173.
- `uv run -m agent` works the whole queue, `uv run -m agent --cap 5` works at most five claims, and `uv run -m agent CLM-1001` works one claim. The backend must be running.
- `uv run -m backend.seed` resets the database from `data/`. Do this before a live run, and after pulling a change to the database schema.
- `npm run check` runs every check.

## Known limits

- If the whole agent process is killed, the claim it was working stays in progress. Reset it with `uv run -m backend.seed`.
- If the model fails for the queue agent itself after its retries, the run stops without a summary. Claims already worked keep their decisions.
- Claims are worked one at a time.
