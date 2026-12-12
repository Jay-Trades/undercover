# System design notes

Notes on how UnderCover was built and why, for design reviews. The plans themselves are in `docs/PLAN.md` (the pilot) and `docs/PLAN_HARNESS.md` (the harness).

## The harness (Week 1 Day 5)

### The problem

The pilot was one agent that the CLI pointed at one claim at a time. It read the whole policy wording on every claim, and if it failed partway the claim stayed "in progress" for good. The brief asked for an agent that runs the whole queue by itself, plans its work where people can see it, reads the claims manual a section at a time, and recovers from failures without anyone stepping in.

### The shape we chose

Two agents, both plain LangChain `create_agent`:

```mermaid
flowchart LR
    CLI["uv run -m agent --cap 5"] --> Q[queue agent]
    Q -- "list_waiting_claims, write_todos" --> API[(backend API)]
    Q -- "work_claim(id)" --> W[work_claim in code]
    W -- "new thread" --> C[claim agent]
    C -- "claim, policy, history, sections" --> API
    C -- "record_decision, pay_claim" --> API
    W -- "on failure: release" --> API
    W -- "one line" --> Q
```

- The **queue agent** lists the waiting claims, writes a to-do list, works the claims one at a time and writes a summary.
- The **claim agent** works one claim from an empty conversation and reports back in one line.

### The steps, in order

1. **Backend first.** Added a `runs` table (cap, to-do list, summary), section-by-section routes for the wording and the manual, an `attempts` column, a `needs_handler` status and a `release_claim` route. Split the instructions into `queue.md` and `claim.md`.
2. **The claim agent.** Swapped the whole-wording tool for `list_sections` and `read_section`, added retry and call-limit middleware, and wrapped it all in `work_claim`, which starts the claim, runs the agent and releases the claim if anything goes wrong.
3. **The queue agent.** Three tools (`list_waiting_claims`, `write_todos`, `work_claim`), a cap enforced in code and a missed-claim check after the agent stops.
4. **The dashboard.** A run panel on the queue page, a "What the agent read" list on the claim page, and both sets of instructions.
5. **A real run** capped at five claims on DeepSeek V4.1 Flash.

### The hard decisions

**A subagent is just a fresh agent behind a tool.** We didn't add Deep Agents or another framework. `work_claim` builds a new claim agent on a new thread, so each claim starts with an empty conversation. The queue agent only ever sees one line per claim. That keeps its cost per step flat however long the run gets. The trade-off is that the queue agent can't see why a claim was decided the way it was, only the result. That's fine for planning.

**Rules that matter live in code, not in the prompt.** This is the same idea as the pilot's $1,000 rule:
- The cap: `work_claim` refuses once the run has started its cap of distinct claims. A model that ignores "work five claims" still can't spend more.
- No double decisions or payments: the backend already returns 409 for a second decision or payment, so a retried claim can't be decided twice.
- Retry counting: `attempts` is stored on the claim in the database, not in the agent's memory, so it survives a restart.

**Failures are handled in exactly one place.** The code standards say "let it raise". `work_claim` is the one place that can really handle a failure: it catches any exception from the claim agent, calls `release_claim` and returns a line saying what went wrong. Everything below it still raises. Short outages are retried earlier, by LangChain's own middleware (`ModelRetryMiddleware` for the model provider, `ToolRetryMiddleware` for connection errors to the backend). A looping agent is stopped by `ModelCallLimitMiddleware`, which ends the run without a decision. `work_claim` notices the claim is still in progress and releases it.

**The backend decides what a failed claim becomes.** A first failure before a decision goes back to `waiting`. A second failure, or any failure after a decision was recorded, goes to `needs_handler`. Keeping this in one route means the agent can't get it wrong.

**"Did I miss a claim?" is a database query, so code asks it.** When the queue agent stops, `run_queue` checks for waiting claims it could still work within its cap, and sends the agent back with their ids, at most twice. If claims are still left after that, it adds them to the summary instead of looping forever.

**To-do list: our own tool, not `TodoListMiddleware`.** LangChain's middleware keeps the list inside the agent's state, which the dashboard can't see. Our `write_todos` tool is a thin call to the backend, like every other tool.

**Reading by section, not search.** The manual and the wording are two short markdown files with numbered sections. Contents plus "read section N" is how a handler uses them, and it needs no embeddings or index. The read sections are logged as steps (`Read claims manual 9: Repeat claims`), and the claim page lists them. We considered a separate table for reads, but the steps already record every tool call.

**Sequential, not parallel.** Claims run one at a time. It keeps the SQLite database and the logs simple. Parallel claim agents come later in the course with the swarm.

**The queue table polls fast during a run.** We found this during the live run. The pilot's queue page polled every 2 seconds only while a claim was in progress. Between two claims nothing is in progress, so it dropped to 30 seconds and lagged behind the run panel. Now the queue page polls fast while the latest run hasn't finished.

### Known limits

- If the whole process is killed (not just one claim failing), the claim it was working stays in progress. `uv run -m backend.seed` resets it.
- If the model provider fails for the queue agent itself after its retries, the run stops without a summary. Claims already worked are fine, and the next run picks up the rest.

## Restructure: one job per module (after the harness)

### What was wrong

- `agent/main.py` did six jobs: config and the model, the HTTP client, the claim agent's seven tools, step logging, the agent loop, and failure handling. The queue agent imported its helpers (`backend`, `call`, `describe`, `model`, `retries`) and its constants, so the tests had to patch `backend` in two modules.
- The streaming loop was written twice, once in each agent.
- `backend/main.py` held the app, the claim routes, the record routes, the instructions route and every model, while runs and documents already had their own routers. `sign_off_claim` called the `get_claim` route function.
- There were no circular imports, before or after. The real problem was one module that everything leaned on.

### Why it happened

The pilot put the whole agent in `agent/main.py` at 149 lines, which was fine for one agent. The harness plan said "`agent/main.py` becomes the claim agent", and the queue agent was added next to it, importing from it. The rules we had pushed that way: "follow the repo's existing patterns", "keep diffs small, suggest refactors separately" and "no new layers". The only structure checks were size limits (400 lines a file), and 249 lines passed. Nothing said one job per module, or what `main.py` may hold.

### What we changed

```mermaid
flowchart TD
    CLI[__main__.py] --> QA[queue_agent.py] & CA[claim_agent.py]
    QA --> QT[queue_tools.py] --> CA
    CA --> CT[claim_tools.py]
    QA & CA --> S[steps.py] & L[llm.py]
    QT & CT & QA & CA --> API[backend_client.py]
```

- The agent is split by job. Imports point one way: the command line, then the agents, then the tools, then the shared clients. Modules import a module (`from agent import backend_client`, then `backend_client.client()`), so the tests patch one place.
- One `steps.stream()` runs either agent, with a callback for where each step goes: the claim's log, or the terminal.
- The backend has one router per resource (`claims.py`, `records.py`, `documents.py`, `runs.py`), and `main.py` only builds the app. A shared `claim_detail()` helper replaces the route calling a route.
- The dashboard's claim page panels moved to `ClaimPanels.tsx`.
- The rules that would have stopped this are now in `docs/CODE_STANDARDS.md` (Structure) and `docs/PROCESS.md` (a structure check on every phase).
