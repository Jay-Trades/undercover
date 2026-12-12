import subprocess

from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)

CLAIM = "/api/claims/CLM-1001"


def claim() -> dict:
    return client.get(CLAIM).json()


def release() -> int:
    return client.post(f"{CLAIM}/release", json={"reason": "Timed out."}).status_code


def test_a_run_keeps_its_todos_and_summary():
    assert client.get("/api/runs/latest").status_code == 404
    run = client.post("/api/runs", json={"cap": 5}).json()
    assert run["cap"] == 5
    assert run["todos"] == []
    todos = [
        {"text": "Work CLM-1001", "status": "completed"},
        {"text": "Work CLM-1002", "status": "in_progress"},
    ]
    client.put(f"/api/runs/{run['run_id']}/todos", json={"todos": todos})
    client.post(f"/api/runs/{run['run_id']}/finish", json={"summary": "Done."})
    latest = client.get("/api/runs/latest").json()
    assert latest["todos"] == todos
    assert latest["summary"] == "Done."
    assert latest["finished_at"]


def test_an_uncapped_run_and_a_missing_run():
    assert client.post("/api/runs", json={"cap": None}).json()["cap"] is None
    assert client.post("/api/runs/99/finish", json={"summary": "x"}).status_code == 404


def test_todo_status_is_checked():
    run = client.post("/api/runs", json={"cap": 1}).json()
    bad = {"todos": [{"text": "Work CLM-1001", "status": "maybe"}]}
    assert client.put(f"/api/runs/{run['run_id']}/todos", json=bad).status_code == 422


def test_a_failed_claim_goes_back_then_is_left_for_a_handler():
    client.post(f"{CLAIM}/start")
    assert release() == 200
    assert claim()["status"] == "waiting"
    assert "back in the queue" in claim()["steps"][-1]["text"]
    assert client.post(f"{CLAIM}/start").status_code == 200
    assert release() == 200
    assert claim()["status"] == "needs_handler"
    assert "left for a handler" in claim()["steps"][-1]["text"]
    assert client.post(f"{CLAIM}/start").status_code == 409


def test_a_claim_that_fails_after_its_decision_is_left_for_a_handler():
    client.post(f"{CLAIM}/start")
    client.post(
        f"{CLAIM}/decision",
        json={
            "decision": "approve",
            "payout": 420,
            "reason": "Covered.",
            "policy_section": "Section 3, Trip Delay",
        },
    )
    assert release() == 200
    detail = claim()
    assert detail["status"] == "needs_handler"
    assert detail["decision"]["payout"] == 420


def test_only_a_claim_in_progress_can_be_released():
    assert release() == 409


def test_sections_of_both_documents():
    manual = client.get("/api/documents/claims_manual/sections").json()
    wording = client.get("/api/documents/policy_wording/sections").json()
    assert len(manual) == 14
    assert len(wording) == 12
    assert manual[8] == {"number": 9, "heading": "Repeat claims"}
    section = client.get("/api/documents/claims_manual/sections/9").json()
    assert "third claim" in section["text"]
    assert "## 10." not in section["text"]


def test_unknown_sections_and_documents_are_refused():
    assert client.get("/api/documents/claims_manual/sections/99").status_code == 404
    assert client.get("/api/documents/evals/sections").status_code == 422


def test_seed_removes_runs():
    client.post("/api/runs", json={"cap": 5})
    subprocess.run(["uv", "run", "-m", "backend.seed"], check=True)  # noqa: S607
    assert client.get("/api/runs/latest").status_code == 404
