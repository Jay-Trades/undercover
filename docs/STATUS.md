# Status

The pilot is being built from `docs/PLAN.md`.

## Built

- `backend/`: FastAPI on SQLite (`backend/db.py`). The database is `undercover.db`, or the path in `UNDERCOVER_DB`, and it's seeded from `data/` on first start. Read routes: the claims queue, a claim in full, policies, a customer's claim history, the policy wording, the agent's instructions (`backend/instructions.md`) and the handlers. Action routes: start a claim, record a step, record a decision, pay and sign off. A payout over $1,000 can only be paid by a handler's sign-off.
- `agent/`: `run(claim_id, thread_id)` marks the claim in progress, loads the instructions from the backend, and runs a LangChain agent with six tools: get the claim, the policy, the claim history and the policy wording, record the decision, and pay. Each tool call and result is logged to the claim's steps. It uses `MODEL_NAME`, or `openai/gpt-6-luna` at low effort.
- `dashboard/`: React with hash routes. The queue (`#/`) with a count of each status, a claim in full (`#/claims/CLM-1001`) with its decision, steps and policy, and the agent's instructions, read only (`#/instructions`). Styled to `docs/BRAND.md`, in light and dark. The queue polls every 2 seconds while a claim is in progress and every 30 seconds otherwise, and pauses in a hidden tab. A claim polls while it's in progress or waiting. A claim waiting for sign-off has a form to sign off as a handler, which pays it.
- `e2e/`: Playwright tests of the queue, a claim, the instructions, live steps and sign-off. They run their own backend on port 8001 with a fresh database (`e2e/undercover-e2e.db`) and the dashboard on 5174.

## Run it

- `npm run dev` starts the backend on port 8000 and the dashboard on 5173.
- `uv run -m agent` works every waiting claim in queue order, and `uv run -m agent CLM-1001` works one claim. The backend must be running.
- `uv run -m backend.seed` resets the database from `data/`.
- `npm run check` runs every check.
