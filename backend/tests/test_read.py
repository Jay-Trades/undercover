import json
from pathlib import Path

from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from pydantic import BaseModel

from backend import db
from backend.main import app

client = TestClient(app)

PERSONAL_FIELDS = ["name", "email", "phone", "date_of_birth", "address"]


def test_queue_is_seeded_waiting_in_order():
    claims = client.get("/api/claims").json()
    assert [claim["claim_id"] for claim in claims] == [
        f"CLM-{number}" for number in range(1001, 1026)
    ]
    assert {claim["status"] for claim in claims} == {"waiting"}
    assert claims[0]["decision"] is None


def test_get_claim():
    detail = client.get("/api/claims/CLM-1001").json()
    assert detail["claim"]["policy_id"] == "POL-2001"
    assert detail["status"] == "waiting"
    assert detail["steps"] == []
    assert detail["payment"] is None


def test_get_policy():
    assert client.get("/api/policies/POL-2001").json()["plan"] == "premium"


def test_claim_history_has_no_personal_details():
    response = client.get("/api/customers/CUS-3001/claim-history")
    assert response.json()[0]["claim_id"] == "CLM-0412"
    for field in PERSONAL_FIELDS:
        assert f'"{field}"' not in response.text


def test_policy_wording_and_instructions():
    wording = client.get("/api/policy-wording").json()["text"]
    assert "How we work out your payment" in wording
    instructions = client.get("/api/instructions").json()["text"]
    assert "UnderCover Agent" in instructions


def test_list_handlers():
    names = [handler["name"] for handler in client.get("/api/handlers").json()]
    assert names == ["Dana Whitfield", "Marcus Oyelaran", "Priya Raman"]


def test_unknown_ids_are_404():
    for path in [
        "/api/claims/CLM-9999",
        "/api/policies/POL-9999",
        "/api/customers/CUS-9999/claim-history",
    ]:
        assert client.get(path).status_code == 404


def test_lifespan_seeds_a_missing_database():
    db.db_path().unlink()
    with TestClient(app) as started:
        assert len(started.get("/api/claims").json()) == 25


def test_seeding_never_reads_evals(monkeypatch):
    paths_read = []
    original_read_text = Path.read_text

    def recording_read_text(path, *args, **kwargs):
        paths_read.append(str(path))
        return original_read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", recording_read_text)
    db.reset()
    assert paths_read
    assert not [path for path in paths_read if "evals" in path]


def test_no_response_has_eval_fields():
    responses = [client.get("/api/claims").text]
    for claim in client.get("/api/claims").json():
        detail = client.get(f"/api/claims/{claim['claim_id']}").json()
        responses.append(json.dumps(detail))
    for text in responses:
        assert '"failure_class":' not in text
        assert '"difficulty":' not in text


def test_every_route_follows_the_api_rules():
    routes = [route for route in app.routes if isinstance(route, APIRoute)]
    assert routes
    for route in routes:
        assert route.operation_id, route.path
        docstring = route.endpoint.__doc__ or ""
        assert docstring, route.path
        assert "\n" not in docstring.strip(), route.path
        inputs = route.dependant.path_params + route.dependant.query_params
        for field in inputs:
            assert field.field_info.is_required(), (route.path, field.name)
        for field in route.dependant.body_params:
            model = field.field_info.annotation
            assert isinstance(model, type), (route.path, field.name)
            assert issubclass(model, BaseModel), (route.path, field.name)
            for name, model_field in model.model_fields.items():
                assert model_field.is_required(), (route.path, name)
