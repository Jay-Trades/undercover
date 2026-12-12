"""Test helpers: stub models with scripted replies, and the backend in process."""

from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent import backend_client, llm
from backend.main import app

CLAIM = "CLM-1001"


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    def bind_tools(self, tools, **kwargs):
        return self


class FailingModel(StubModel):
    """A chat model whose provider is always down."""

    def _generate(self, *args, **kwargs):
        raise RuntimeError("provider down")


def tool_call(name: str, args: dict, call_id: str) -> AIMessage:
    return AIMessage(
        content="", tool_calls=[{"name": name, "args": args, "id": call_id}]
    )


def decision(payout: float, claim_id: str = CLAIM) -> dict:
    return {
        "claim_id": claim_id,
        "decision": "approve",
        "payout": payout,
        "reason": "The flight was canceled for a crew problem.",
        "policy_section": "Section 3, Trip Delay",
    }


def stub(replies: list[AIMessage]) -> StubModel:
    return StubModel(messages=iter(replies))


def use_test_backend(monkeypatch) -> TestClient:
    """Point the agents at the backend in process, with no wait between retries."""
    monkeypatch.setattr(backend_client, "client", lambda: TestClient(app))
    monkeypatch.setattr(llm, "RETRY_DELAY", 0)
    return TestClient(app)
