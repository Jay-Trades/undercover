from fastapi.testclient import TestClient
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage

from agent import __main__ as cli
from agent import main, queue_agent
from agent.tests.stubs import FailingModel, stub, tool_call
from backend.main import app


def use_test_backend(monkeypatch) -> TestClient:
    monkeypatch.setattr(main, "backend", lambda: TestClient(app))
    monkeypatch.setattr(queue_agent, "backend", lambda: TestClient(app))
    monkeypatch.setattr(main, "RETRY_DELAY", 0)
    return TestClient(app)


def declines(claim_id: str) -> BaseChatModel:
    """A claim agent that declines the claim."""
    body = {
        "claim_id": claim_id,
        "decision": "decline",
        "payout": 0,
        "reason": "Not covered.",
        "policy_section": "Section 9, General exclusions",
    }
    return stub([tool_call("record_decision", body, "1"), AIMessage("Declined.")])


def fails() -> BaseChatModel:
    """A claim agent whose model provider is down."""
    return FailingModel(messages=iter([]))


def use_claim_agents(monkeypatch, models: dict[str, list[BaseChatModel]]) -> None:
    """Give each claim its next scripted claim agent, in the order worked."""
    real_work_claim = main.work_claim
    monkeypatch.setattr(
        main,
        "work_claim",
        lambda claim_id: real_work_claim(claim_id, models[claim_id].pop(0)),
    )


def work(claim_id: str, call_id: str) -> AIMessage:
    return tool_call("work_claim", {"claim_id": claim_id}, call_id)


def status(client: TestClient, claim_id: str) -> str:
    return client.get(f"/api/claims/{claim_id}").json()["status"]


def waiting(client: TestClient) -> list[str]:
    claims = client.get("/api/claims").json()
    return [claim["claim_id"] for claim in claims if claim["status"] == "waiting"]


def test_the_cap_stops_the_run_and_leaves_the_rest_waiting(monkeypatch):
    client = use_test_backend(monkeypatch)
    use_claim_agents(
        monkeypatch,
        {"CLM-1001": [declines("CLM-1001")], "CLM-1002": [declines("CLM-1002")]},
    )
    replies = [
        tool_call("list_waiting_claims", {}, "1"),
        work("CLM-1001", "2"),
        work("CLM-1002", "3"),
        work("CLM-1003", "4"),
        AIMessage("Two declined."),
    ]
    assert queue_agent.run_queue(2, stub(replies)) == "Two declined."
    assert status(client, "CLM-1002") == "decided"
    assert status(client, "CLM-1003") == "waiting"
    assert len(waiting(client)) == 23


def test_a_failed_claim_does_not_stop_the_run_and_is_tried_again(monkeypatch):
    client = use_test_backend(monkeypatch)
    use_claim_agents(
        monkeypatch,
        {
            "CLM-1001": [fails(), declines("CLM-1001")],
            "CLM-1002": [declines("CLM-1002")],
        },
    )
    replies = [
        work("CLM-1001", "1"),
        work("CLM-1002", "2"),
        work("CLM-1001", "3"),
        AIMessage("Done."),
    ]
    queue_agent.run_queue(2, stub(replies))
    assert status(client, "CLM-1002") == "decided"
    detail = client.get("/api/claims/CLM-1001").json()
    assert detail["status"] == "decided"
    assert any("back in the queue" in step["text"] for step in detail["steps"])


def test_a_claim_that_fails_twice_is_left_for_a_handler(monkeypatch):
    client = use_test_backend(monkeypatch)
    use_claim_agents(monkeypatch, {"CLM-1001": [fails(), fails()]})
    replies = [work("CLM-1001", "1"), work("CLM-1001", "2"), AIMessage("One left.")]
    queue_agent.run_queue(1, stub(replies))
    assert status(client, "CLM-1001") == "needs_handler"
    run = client.get("/api/runs/latest").json()
    assert run["summary"] == "One left."
    assert run["finished_at"]


def test_the_missed_claim_check_sends_the_agent_back(monkeypatch):
    client = use_test_backend(monkeypatch)
    use_claim_agents(
        monkeypatch,
        {"CLM-1001": [declines("CLM-1001")], "CLM-1002": [declines("CLM-1002")]},
    )
    replies = [
        work("CLM-1001", "1"),
        AIMessage("Done."),
        work("CLM-1002", "2"),
        AIMessage("Both done."),
    ]
    assert queue_agent.run_queue(2, stub(replies)) == "Both done."
    assert status(client, "CLM-1002") == "decided"


def test_the_missed_claim_check_gives_up_and_says_what_is_left(monkeypatch):
    client = use_test_backend(monkeypatch)
    replies = [AIMessage("Done."), AIMessage("Done."), AIMessage("Done.")]
    summary = queue_agent.run_queue(1, stub(replies))
    assert summary.endswith("Still waiting within the cap: CLM-1001.")
    assert client.get("/api/runs/latest").json()["summary"] == summary


def test_the_todo_list_is_saved_on_the_run(monkeypatch):
    client = use_test_backend(monkeypatch)
    use_claim_agents(monkeypatch, {"CLM-1001": [declines("CLM-1001")]})
    todos = [{"text": "Work CLM-1001", "status": "in_progress"}]
    done = [{"text": "Work CLM-1001", "status": "completed"}]
    replies = [
        tool_call("write_todos", {"todos": todos}, "1"),
        work("CLM-1001", "2"),
        tool_call("write_todos", {"todos": done}, "3"),
        AIMessage("Declined one."),
    ]
    queue_agent.run_queue(1, stub(replies))
    run = client.get("/api/runs/latest").json()
    assert run["cap"] == 1
    assert run["todos"] == done


def test_a_claim_that_is_not_waiting_is_not_worked(monkeypatch):
    client = use_test_backend(monkeypatch)
    client.post("/api/claims/CLM-1001/start")
    replies = [work("CLM-1001", "1"), AIMessage("Done.")]
    queue_agent.run_queue(0, stub(replies))
    steps = client.get("/api/claims/CLM-1001").json()["steps"]
    assert steps == []


def test_cli_runs_the_queue_or_one_claim(monkeypatch):
    runs = []
    monkeypatch.setattr(cli, "run_queue", runs.append)
    monkeypatch.setattr(cli, "work_claim", runs.append)
    cli.main([])
    cli.main(["--cap", "5"])
    cli.main(["CLM-1007"])
    assert runs == [None, 5, "CLM-1007"]
