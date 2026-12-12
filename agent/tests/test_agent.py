from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from agent import __main__ as cli
from agent import main
from agent.tests.stubs import CLAIM, FailingModel, decision, stub, tool_call
from backend.main import app


def use_test_backend(monkeypatch) -> TestClient:
    client = TestClient(app)
    monkeypatch.setattr(main, "backend", lambda: TestClient(app))
    monkeypatch.setattr(main, "RETRY_DELAY", 0)
    return client


def claim(client: TestClient) -> dict:
    return client.get(f"/api/claims/{CLAIM}").json()


def test_work_claim_reads_sections_approves_and_pays(monkeypatch):
    client = use_test_backend(monkeypatch)
    manual = {"document": "claims_manual"}
    replies = [
        tool_call("get_claim", {"claim_id": CLAIM}, "1"),
        tool_call("get_policy", {"policy_id": "POL-2001"}, "2"),
        tool_call("get_claim_history", {"customer_id": "CUS-3001"}, "3"),
        tool_call("list_sections", manual, "4"),
        tool_call("read_section", {**manual, "number": 9}, "5"),
        tool_call("read_section", {"document": "policy_wording", "number": 3}, "6"),
        tool_call("record_decision", decision(420), "7"),
        tool_call("pay_claim", {"claim_id": CLAIM, "amount": 420}, "8"),
        AIMessage(content="Approved for $420.00."),
    ]
    line = main.work_claim(CLAIM, stub(replies))
    assert line == f"{CLAIM}: approve, payout $420.00, decided."
    detail = claim(client)
    assert detail["payment"]["amount"] == 420
    steps = [step["text"] for step in detail["steps"]]
    calls = [text.split("(")[0] for text in steps if text.startswith("Called")]
    assert calls[0] == "Called get_claim"
    assert calls[-2:] == ["Called record_decision", "Called pay_claim"]
    assert "Read claims manual 9: Repeat claims" in steps
    assert "Read policy wording 3: Trip Delay" in steps
    assert steps[-1] == "Agent: Approved for $420.00."


def test_payment_over_the_limit_is_refused_to_the_agent(monkeypatch):
    client = use_test_backend(monkeypatch)
    replies = [
        tool_call("record_decision", decision(1500), "1"),
        tool_call("pay_claim", {"claim_id": CLAIM, "amount": 1500}, "2"),
        AIMessage(content="Approved, waiting for sign-off."),
    ]
    line = main.work_claim(CLAIM, stub(replies))
    assert line.endswith("waiting for sign off.")
    detail = claim(client)
    assert detail["payment"] is None
    refusal = [
        step["text"] for step in detail["steps"] if "pay_claim returned" in step["text"]
    ]
    assert "sign-off" in refusal[0]


def test_a_model_that_fails_puts_the_claim_back(monkeypatch):
    client = use_test_backend(monkeypatch)
    line = main.work_claim(CLAIM, FailingModel(messages=iter([])))
    assert "failed (RuntimeError: provider down)" in line
    assert "back in the queue" in line
    detail = claim(client)
    assert detail["status"] == "waiting"
    assert "provider down" in detail["steps"][-1]["text"]


def test_an_agent_that_stops_without_a_decision_puts_the_claim_back(monkeypatch):
    client = use_test_backend(monkeypatch)
    line = main.work_claim(CLAIM, stub([AIMessage(content="I need to think.")]))
    assert "stopped before it finished" in line
    assert claim(client)["status"] == "waiting"


def test_an_agent_that_loops_is_stopped_and_released(monkeypatch):
    client = use_test_backend(monkeypatch)
    replies = [
        tool_call("get_claim", {"claim_id": CLAIM}, str(number))
        for number in range(main.CLAIM_CALL_LIMIT + 5)
    ]
    main.work_claim(CLAIM, stub(replies))
    detail = claim(client)
    assert detail["status"] == "waiting"
    calls = [step for step in detail["steps"] if step["text"] == "Called get_claim"]
    assert len(calls) <= main.CLAIM_CALL_LIMIT


def test_a_claim_that_is_not_waiting_is_not_started(monkeypatch):
    client = use_test_backend(monkeypatch)
    client.post(f"/api/claims/{CLAIM}/start")
    line = main.work_claim(CLAIM, stub([]))
    assert line == f"{CLAIM}: not started, {CLAIM} is in_progress, not waiting."


def test_agent_tools_never_reach_evals_or_personal_details(monkeypatch):
    use_test_backend(monkeypatch)
    assert {agent_tool.name for agent_tool in main.TOOLS} == {
        "get_claim",
        "get_policy",
        "get_claim_history",
        "list_sections",
        "read_section",
        "record_decision",
        "pay_claim",
    }
    history = main.get_claim_history.invoke({"customer_id": "CUS-3001"})
    assert "email" not in history
    section = main.read_section.invoke({"document": "policy_wording", "number": 10})
    assert "How we work out your payment" in section


def test_long_steps_are_shortened():
    assert main.shorten("x" * 1000) == "x" * main.STEP_LENGTH + "..."
    assert main.shorten("short") == "short"


def test_model_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    default = main.model()
    assert default.model_name == "deepseek/deepseek-v4.1-flash"
    assert default.reasoning_effort == "low"
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert main.model().model_name == "openrouter/free"


def test_cli_works_one_claim(monkeypatch):
    worked = []
    monkeypatch.setattr(cli, "work_claim", worked.append)
    cli.main(["CLM-1007"])
    assert worked == ["CLM-1007"]
