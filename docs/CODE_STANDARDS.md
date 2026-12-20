# Code standards

1. Keep it simple, do not overcomplicate.
2. Comments only when necessary.
3. Be concise: a short README and no emojis.
4. Avoid overly defensive code. Handle exceptions only when necessary. Otherwise let it raise. no None checks or try/except "just in case".
5. Use uv: ALWAYS `uv run`, NEVER `python3`.
6. TypeScript: strict mode, never `any`.
7. Write readable code with descriptive variable names that are easy for humans to understand. For example a for loop vs list comprehension or deeply nested 1 line code.

## Structure

8. One job per module, and the file is named for its job. If you can't describe a module in one line without "and", split it.
9. `main.py` and `__main__.py` only wire things up: build the app, include the routers, parse the command line. No tools, routes, models or business logic in them.
10. Backend: one router module per resource (`claims.py`, `records.py`, `documents.py`, `runs.py`), holding that resource's routes and request and response models. A route never calls another route function; share a helper instead.
11. Agent: each agent's tools in `<name>_tools.py`, its loop in `<name>_agent.py`, and what they share (`backend_client.py` for the backend, `llm.py` for the model, `steps.py` for running and logging) in its own module.
12. Imports point one way: entry points, then agents or routers, then tools or helpers, then shared clients and `db.py`. A lower module never imports a higher one, and there are no circular imports.
13. Import the module, not names copied out of it (`from agent import backend_client`, then `backend_client.client()`), so a test patches one place. Never import another module's helpers to reuse them; move them to a shared module.
14. When the same loop or block appears a second time, extract it then.
15. Code that talks to another service lives with the caller, in a module named for what it talks to (`agent/backend_client.py`, not `agent/api.py`). The agent never imports from `backend/`: it reaches the backend only over HTTP, so the two can run and deploy apart.
16. These rules beat "follow the existing pattern" and "keep diffs small". If a change adds to a file that already breaks them, split the file first, in the same change, and say so.

# Global working rules (all projects)

<!-- Installed to ~/.claude/agent-rules.md and loaded by ~/.claude/CLAUDE.md. -->
<!-- A repo's own AGENTS.md / CLAUDE.md wins where it says otherwise. -->

## Workflow

- Read the files you'll change and their callers before editing. Don't guess APIs, columns or signatures.
- Run the tests before changing anything. Use red/green TDD for bug fixes and features.
- Non-trivial change (more than 2 modules, new data flow, any schema change): write a short plan with a Mermaid diagram first.
- Keep diffs small. Change only what the task needs; suggest other refactors separately.
- Before saying done: run the repo's check command, then report what you verified and what you didn't.

## Code

- Follow the repo's existing patterns and exemplar files over these defaults.
- Dependencies point inward: entry points (HTTP, CLI, jobs) → services → domain. No circular imports.
- Search for an existing helper before writing one. Extract shared code on the 2nd–3rd real duplicate. No new abstraction layers or frameworks without asking.
- Limits (a hook enforces them): files ~400 lines, functions ~60, complexity 10, nesting 3, params 4. If you hit one, split by responsibility; never suppress the rule.
- No defensive code for cases that can't happen. Catch an error only where you can handle it; otherwise let it raise. Never return a default to hide a failure.

## Data

- Read the schema before writing queries. Never invent tables, columns or relationships.
- Every table has a primary key; relationships are real foreign keys. Schema changes go in a new migration only.

## Boundaries

- Ask first: schema changes, new dependencies, public API changes, CI/config changes, deleting files.
- Never: commit secrets; edit generated or vendored code; skip or weaken a failing test; disable a lint rule or type check; use `git commit --no-verify`; claim something works without running it.
