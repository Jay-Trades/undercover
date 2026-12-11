from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent import __main__ as cli
from agent import main
from backend.main import app

CLAIM = "CLM-1001"


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    def bind_tools(self, tools, **kwargs):
        return self


def tool_call(name: str, args: dict, call_id: str) -> AIMessage:
    return AIMessage(
        content="", tool_calls=[{"name": name, "args": args, "id": call_id}]
    )


def decision(payout: float) -> dict:
    return {
        "claim_id": CLAIM,
        "decision": "approve",
        "payout": payout,
        "reason": "The flight was canceled for a crew problem.",
        "policy_section": "Section 3, Trip Delay",
    }


def stub(replies: list[AIMessage]) -> StubModel:
    return StubModel(messages=iter(replies))


def use_test_backend(monkeypatch) -> TestClient:
    client = TestClient(app)
    monkeypatch.setattr(main, "backend", lambda: TestClient(app))
    return client


def test_run_approves_and_pays_under_the_limit(monkeypatch):
    client = use_test_backend(monkeypatch)
    replies = [
        tool_call("get_claim", {"claim_id": CLAIM}, "1"),
        tool_call("get_policy", {"policy_id": "POL-2001"}, "2"),
        tool_call("get_claim_history", {"customer_id": "CUS-3001"}, "3"),
        tool_call("get_policy_wording", {}, "4"),
        tool_call("record_decision", decision(420), "5"),
        tool_call("pay_claim", {"claim_id": CLAIM, "amount": 420}, "6"),
        AIMessage(content="Approved for $420.00."),
    ]
    assert main.run(CLAIM, "thread-1", stub(replies)) == "Approved for $420.00."
    detail = client.get(f"/api/claims/{CLAIM}").json()
    assert detail["status"] == "decided"
    assert detail["payment"]["amount"] == 420
    calls = [
        step["text"] for step in detail["steps"] if step["text"].startswith("Called")
    ]
    assert [text.split("(")[0] for text in calls] == [
        "Called get_claim",
        "Called get_policy",
        "Called get_claim_history",
        "Called get_policy_wording",
        "Called record_decision",
        "Called pay_claim",
    ]
    assert any(
        step["text"].startswith("get_policy returned") for step in detail["steps"]
    )
    assert detail["steps"][-1]["text"] == "Agent: Approved for $420.00."


def test_payment_over_the_limit_is_refused_to_the_agent(monkeypatch):
    client = use_test_backend(monkeypatch)
    replies = [
        tool_call("record_decision", decision(1500), "1"),
        tool_call("pay_claim", {"claim_id": CLAIM, "amount": 1500}, "2"),
        AIMessage(content="Approved, waiting for sign-off."),
    ]
    main.run(CLAIM, "thread-1", stub(replies))
    detail = client.get(f"/api/claims/{CLAIM}").json()
    assert detail["status"] == "waiting_for_sign_off"
    assert detail["payment"] is None
    refusal = [
        step["text"] for step in detail["steps"] if "pay_claim returned" in step["text"]
    ]
    assert "sign-off" in refusal[0]


def test_agent_tools_never_reach_evals_or_personal_details(monkeypatch):
    use_test_backend(monkeypatch)
    assert {agent_tool.name for agent_tool in main.TOOLS} == {
        "get_claim",
        "get_policy",
        "get_claim_history",
        "get_policy_wording",
        "record_decision",
        "pay_claim",
    }
    history = main.get_claim_history.invoke({"customer_id": "CUS-3001"})
    assert "email" not in history
    assert "How we work out your payment" in main.get_policy_wording.invoke({})


def test_long_steps_are_shortened():
    assert main.shorten("x" * 1000) == "x" * main.STEP_LENGTH + "..."
    assert main.shorten("short") == "short"


def test_model_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    assert main.model().model_name == "openai/gpt-6-luna"
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert main.model().model_name == "openrouter/free"


def test_cli_works_every_waiting_claim_in_order(monkeypatch):
    client = use_test_backend(monkeypatch)
    monkeypatch.setattr(cli, "backend", lambda: TestClient(app))
    client.post("/api/claims/CLM-1002/start")
    worked = []
    monkeypatch.setattr(cli, "run", lambda claim_id, thread_id: worked.append(claim_id))
    cli.main([])
    assert worked[:3] == ["CLM-1001", "CLM-1003", "CLM-1004"]
    assert len(worked) == 24


def test_cli_works_one_claim(monkeypatch):
    worked = []
    monkeypatch.setattr(cli, "run", lambda claim_id, thread_id: worked.append(claim_id))
    cli.main(["CLM-1007"])
    assert worked == ["CLM-1007"]
