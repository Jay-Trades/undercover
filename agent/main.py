"""The claim agent: works one claim from a clean start and reports back in a line."""

import json
import os
import uuid
from typing import Any, Literal

import httpx
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.agents.middleware import (
    ModelCallLimitMiddleware,
    ModelRetryMiddleware,
    ToolRetryMiddleware,
)
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

load_dotenv(override=True)

BACKEND_URL = "http://localhost:8000"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash"
MODEL_TIMEOUT = 60
STEP_LENGTH = 300
RETRIES = 2
RETRY_DELAY = 2.0
CLAIM_CALL_LIMIT = 25
RECURSION_LIMIT = 500

Document = Literal["policy_wording", "claims_manual"]

DOCUMENT_NAMES = {"policy_wording": "policy wording", "claims_manual": "claims manual"}


def backend() -> httpx.Client:
    """Return a client for the UnderCover backend."""
    return httpx.Client(base_url=BACKEND_URL, timeout=30)


def call(method: str, path: str, body: dict[str, Any] | None = None) -> str:
    """Call the backend and return its reply, errors included, for the model."""
    with backend() as client:
        response = client.request(method, path, json=body)
    return response.text


@tool
def get_claim(claim_id: str) -> str:
    """Get a claim: the customer's story, the items claimed and the documents."""
    return call("GET", f"/api/claims/{claim_id}")


@tool
def get_policy(policy_id: str) -> str:
    """Get a policy: the plan, add-ons, purchase date, trip and travelers."""
    return call("GET", f"/api/policies/{policy_id}")


@tool
def get_claim_history(customer_id: str) -> str:
    """Get the customer's earlier claims."""
    return call("GET", f"/api/customers/{customer_id}/claim-history")


@tool
def list_sections(document: Document) -> str:
    """List the numbered sections of the policy wording or the claims manual."""
    return call("GET", f"/api/documents/{document}/sections")


@tool
def read_section(document: Document, number: int) -> str:
    """Read one numbered section of the policy wording or the claims manual."""
    return call("GET", f"/api/documents/{document}/sections/{number}")


@tool
def record_decision(
    claim_id: str,
    decision: Literal["approve", "decline", "refer"],
    payout: float,
    reason: str,
    policy_section: str,
) -> str:
    """Record the decision on a claim, with the payout, reason and policy section."""
    body = {
        "decision": decision,
        "payout": payout,
        "reason": reason,
        "policy_section": policy_section,
    }
    return call("POST", f"/api/claims/{claim_id}/decision", body)


@tool
def pay_claim(claim_id: str, amount: float) -> str:
    """Pay an approved claim its payout."""
    return call("POST", f"/api/claims/{claim_id}/payment", {"amount": amount})


TOOLS = [
    get_claim,
    get_policy,
    get_claim_history,
    list_sections,
    read_section,
    record_decision,
    pay_claim,
]


def model() -> ChatOpenAI:
    """Return the model named in MODEL_NAME, or DeepSeek V4.1 Flash by default."""
    name = os.getenv("MODEL_NAME")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if name else "low",
        timeout=MODEL_TIMEOUT,
        max_retries=0,
    )


def retries() -> list[Any]:
    """Retry the model and the backend through short outages, then give up."""
    return [
        ModelRetryMiddleware(
            max_retries=RETRIES, initial_delay=RETRY_DELAY, on_failure="error"
        ),
        ToolRetryMiddleware(
            max_retries=RETRIES,
            initial_delay=RETRY_DELAY,
            retry_on=(httpx.TransportError,),
            on_failure="error",
        ),
    ]


def shorten(text: str) -> str:
    """Cut a long text down to the length of one step."""
    if len(text) <= STEP_LENGTH:
        return text
    return text[:STEP_LENGTH] + "..."


def describe_result(message: ToolMessage) -> str:
    """Describe a tool's result; a section read is shown by its heading."""
    if message.name == "read_section":
        section = json.loads(message.text)
        if "heading" in section:
            document = DOCUMENT_NAMES[section["document"]]
            return f"Read {document} {section['number']}: {section['heading']}"
    return f"{message.name} returned: {shorten(message.text)}"


def describe(message: BaseMessage) -> list[str]:
    """Describe what one message from the agent did, as steps for the log."""
    steps = []
    if isinstance(message, ToolMessage):
        steps.append(describe_result(message))
    elif isinstance(message, AIMessage):
        if message.text:
            steps.append(f"Agent: {shorten(message.text)}")
        for tool_call in message.tool_calls:
            arguments = ", ".join(
                f"{name}={value}" for name, value in tool_call["args"].items()
            )
            steps.append(f"Called {tool_call['name']}({shorten(arguments)})")
    return steps


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Run the agent on a claim in progress, log each step, and return its reply."""
    with backend() as client:
        instructions = client.get("/api/instructions/claim").json()["text"]
        agent = create_agent(
            llm or model(),
            tools=TOOLS,
            system_prompt=instructions,
            middleware=[
                *retries(),
                ModelCallLimitMiddleware(
                    run_limit=CLAIM_CALL_LIMIT, exit_behavior="end"
                ),
            ],
        )
        reply = ""
        updates = agent.stream(
            {"messages": [{"role": "user", "content": f"Claim {claim_id}"}]},
            config={
                "configurable": {"thread_id": thread_id},
                "recursion_limit": RECURSION_LIMIT,
            },
            stream_mode="updates",
        )
        for update in updates:
            # Middleware nodes send updates with no messages, or none at all.
            for node_output in update.values():
                for message in (node_output or {}).get("messages", []):
                    for step in describe(message):
                        client.post(
                            f"/api/claims/{claim_id}/steps", json={"text": step}
                        )
                    if isinstance(message, AIMessage):
                        reply = message.text
    return reply


def release(claim_id: str, reason: str) -> str:
    """Hand a failed claim back to the backend and say what became of it."""
    with backend() as client:
        response = client.post(
            f"/api/claims/{claim_id}/release", json={"reason": reason}
        )
    response.raise_for_status()
    outcome = {"waiting": "back in the queue", "needs_handler": "left for a handler"}
    return f"{claim_id}: failed ({reason}), {outcome[response.json()['status']]}."


def outcome(claim_id: str) -> str:
    """Describe a worked claim's decision and payout in one line."""
    with backend() as client:
        detail = client.get(f"/api/claims/{claim_id}").json()
    decision = detail["decision"]
    status = detail["status"].replace("_", " ")
    payout = f"${decision['payout']:,.2f}"
    return f"{claim_id}: {decision['decision']}, payout {payout}, {status}."


def work_claim(claim_id: str, llm: BaseChatModel | None = None) -> str:
    """Work one claim with a fresh claim agent and report back in one line."""
    with backend() as client:
        started = client.post(f"/api/claims/{claim_id}/start")
    if started.is_error:
        return f"{claim_id}: not started, {started.json()['detail']}."
    try:
        run(claim_id, str(uuid.uuid4()), llm)
    except Exception as error:  # One bad claim must never stop the run.
        return release(claim_id, f"{type(error).__name__}: {shorten(str(error))}")
    with backend() as client:
        status = client.get(f"/api/claims/{claim_id}").json()["status"]
    if status == "in_progress":
        return release(claim_id, "the agent stopped before it finished the claim")
    return outcome(claim_id)
