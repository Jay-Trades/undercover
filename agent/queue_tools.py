"""The queue agent's tools: list the queue, keep the to-do list, hand over a claim."""

import json
from typing import Literal, TypedDict

from langchain_core.tools import BaseTool, tool

from agent import backend_client, claim_agent


class Todo(TypedDict):
    text: str
    status: Literal["pending", "in_progress", "completed", "needs_handler"]


def queue_tools(run_id: int, cap: int | None, started: set[str]) -> list[BaseTool]:
    """Build the queue agent's tools for one run; `started` collects its claims."""

    @tool
    def list_waiting_claims() -> str:
        """List the waiting claims: id, summary, type, amount and attempts so far."""
        fields = ["claim_id", "summary", "claim_type", "amount_claimed", "attempts"]
        claims = [
            {name: claim[name] for name in fields}
            for claim in backend_client.waiting_claims()
        ]
        return json.dumps(claims)

    @tool
    def write_todos(todos: list[Todo]) -> str:
        """Replace this run's to-do list with these items and their statuses."""
        backend_client.call("PUT", f"/api/runs/{run_id}/todos", {"todos": todos})
        return "To-do list saved."

    @tool("work_claim")
    def hand_over_claim(claim_id: str) -> str:
        """Hand one waiting claim to a fresh claim agent and get a one-line report."""
        waiting = {claim["claim_id"] for claim in backend_client.waiting_claims()}
        if claim_id not in waiting:
            return f"{claim_id} is not waiting."
        if cap is not None and claim_id not in started and len(started) >= cap:
            return f"Refused: this run's cap of {cap} claims is reached."
        started.add(claim_id)
        return claim_agent.work_claim(claim_id)

    return [list_waiting_claims, write_todos, hand_over_claim]
