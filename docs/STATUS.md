# Status

The pilot is being built from `docs/PLAN.md`.

## Built

- `backend/`: FastAPI on SQLite (`backend/db.py`). The database is `undercover.db`, or the path in `UNDERCOVER_DB`, and it's seeded from `data/` on first start. Read routes: the claims queue, a claim in full, policies, a customer's claim history, the policy wording, the agent's instructions (`backend/instructions.md`) and the handlers.
- `agent/`: the skeleton's entry point `run(claim_id, thread_id)`.
- `dashboard/`: the skeleton's health page.

## Run it

- `npm run dev` starts the backend on port 8000 and the dashboard on 5173.
- `npm run check` runs every check.
