"""Run an agent and turn each message it sends into a one-line step for the log."""

import json
from collections.abc import Callable, Iterable, Iterator
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, ToolMessage

STEP_LENGTH = 300
RECURSION_LIMIT = 500

DOCUMENT_NAMES = {"policy_wording": "policy wording", "claims_manual": "claims manual"}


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


def new_messages(updates: Iterable[dict[str, Any]]) -> Iterator[BaseMessage]:
    """Yield each new message from an agent's stream of updates."""
    for update in updates:
        # Middleware nodes send updates with no messages, or none at all.
        for node_output in update.values():
            yield from (node_output or {}).get("messages", [])


def stream(
    agent: Any, message: str, thread_id: str, on_step: Callable[[str], None]
) -> str:
    """Send the agent a message, hand on each step, and return its last reply."""
    updates = agent.stream(
        {"messages": [{"role": "user", "content": message}]},
        config={
            "configurable": {"thread_id": thread_id},
            "recursion_limit": RECURSION_LIMIT,
        },
        stream_mode="updates",
    )
    reply = ""
    for agent_message in new_messages(updates):
        for step in describe(agent_message):
            on_step(step)
        if isinstance(agent_message, AIMessage):
            reply = agent_message.text
    return reply
