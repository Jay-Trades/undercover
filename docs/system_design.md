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
