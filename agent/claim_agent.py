"""The claim agent: works one claim from a clean start and reports back in a line."""

import uuid
from typing import Any

from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware
from langchain_core.language_models import BaseChatModel

from agent import backend_client, llm, steps
from agent.claim_tools import TOOLS

CLAIM_CALL_LIMIT = 25


def build_claim_agent(llm_override: BaseChatModel | None = None) -> Any:
    """Build a claim agent with its tools, instructions and middleware."""
    return create_agent(
        llm_override or llm.model(),
        tools=TOOLS,
        system_prompt=backend_client.instructions("claim"),
        middleware=[
            *llm.retries(),
            ModelCallLimitMiddleware(run_limit=CLAIM_CALL_LIMIT, exit_behavior="end"),
        ],
    )


def run_claim_agent(agent: Any, claim_id: str) -> str:
    """Run the agent on a claim in progress, log each step, and return its reply."""
    with backend_client.client() as client:

        def log_step(step: str) -> None:
            client.post(f"/api/claims/{claim_id}/steps", json={"text": step})

        return steps.stream(agent, f"Claim {claim_id}", str(uuid.uuid4()), log_step)


def release(claim_id: str, reason: str) -> str:
    """Hand a failed claim back to the backend and say what became of it."""
    with backend_client.client() as client:
        response = client.post(
            f"/api/claims/{claim_id}/release", json={"reason": reason}
        )
    response.raise_for_status()
    where = {"waiting": "back in the queue", "needs_handler": "left for a handler"}
    return f"{claim_id}: failed ({reason}), {where[response.json()['status']]}."


def report(claim_id: str) -> str:
    """Describe a worked claim's decision and payout in one line."""
    with backend_client.client() as client:
        detail = client.get(f"/api/claims/{claim_id}").json()
    decision = detail["decision"]
    status = detail["status"].replace("_", " ")
    payout = f"${decision['payout']:,.2f}"
    return f"{claim_id}: {decision['decision']}, payout {payout}, {status}."


def work_claim(claim_id: str, llm_override: BaseChatModel | None = None) -> str:
    """Work one claim with a fresh claim agent and report back in one line."""
    with backend_client.client() as client:
        started = client.post(f"/api/claims/{claim_id}/start")
    if started.is_error:
        return f"{claim_id}: not started, {started.json()['detail']}."
    try:
        run_claim_agent(build_claim_agent(llm_override), claim_id)
    except Exception as error:  # One bad claim must never stop the run.
        reason = f"{type(error).__name__}: {steps.shorten(str(error))}"
        return release(claim_id, reason)
    with backend_client.client() as client:
        status = client.get(f"/api/claims/{claim_id}").json()["status"]
    if status == "in_progress":
        return release(claim_id, "the agent stopped before it finished the claim")
    return report(claim_id)
