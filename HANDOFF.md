# Handoff
_2026-12-20_

## Where we are
The harness (phases 1-5, plan in `docs/PLAN_HARNESS.md`) is built and committed on the `harness-structure` branch, and is now pushed to GitHub. This session split agent creation out of the run functions, then went through the Week 2 Day 1 Langfuse lab: how `run_experiment` calls the task, `*` / `**kwargs`, and Cohen's kappa.

## What changed
- `agent/claim_agent.py`: new `build_claim_agent(llm_override)` creates the agent. `run_claim_agent(agent, claim_id)` only runs it. `work_claim` builds inside its `try`, so a failed build still releases the claim.
- `agent/queue_agent.py`: new `build_queue_agent(run_id, cap, started, llm_override)`, called from `run_queue`.
- `docs/CODE_STANDARDS.md`: rule 4 tightened ("let it raise"), plus a copy of the global working rules.
- `guides/11_async_python.ipynb`, `labs/week2day1.ipynb`: lab runs with outputs.

## Next
- [ ] Open a PR from `harness-structure` into `main` on `Jay-Trades/undercover` (GitHub `main` stops at `caa5548`). Local `main` is 4 commits ahead of `origin/main`; it gets updated when the PR merges.
- [ ] Carry on with Week 2 labs (Day 2 onward).

## Gotchas
- Run all Python checks with `npm run check:python` (ruff, pyright, pytest). Pyright is not in the venv, so `uv run pyright` fails; the pre-commit hook runs it for you.
- Files written on Windows can come out CRLF; ruff/git want LF.
- Langfuse calls the task as `task(item=item)` and evaluators with named arguments, so keep `*` and `**kwargs` in those signatures.
