# Code standards

1. Keep it simple, do not overcomplicate.
2. Comments only when necessary.
3. Be concise: a short README and no emojis.
4. IMPORTANT: avoid overly defensive code. Handle exceptions only when necessary.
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
