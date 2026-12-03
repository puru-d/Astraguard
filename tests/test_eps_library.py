from fastapi.testclient import TestClient

from astraguard.api import app
from astraguard.eps_knowledge import search


def test_project_procedures_do_not_displace_original_chunks():
    query = "solar panel open circuit voltage current sensor failure"
    expected = search(query, k=10, method="lexical")
    assert len(expected) == 10

    with TestClient(app) as client:
        response = client.get(
            "/api/knowledge/search", params={"q": query, "method": "lexical", "k": 10}
        )
        defaults = client.get("/api/knowledge/search", params={"q": query, "method": "lexical"})
        project = client.get("/api/project-procedures/search", params={"q": query})

    assert response.status_code == defaults.status_code == project.status_code == 200
    assert response.json() == expected
    assert defaults.json() == expected[:6]
    assert project.json()
    assert all(chunk["kind"] == "project_procedure" for chunk in project.json())


def test_project_procedure_lookup_and_source():
    procedure_id = "PROC-EPS-SA-002"
    with TestClient(app) as client:
        library = client.get("/api/procedures")
        response = client.get("/api/project-procedures/search", params={"q": procedure_id})
        assert response.status_code == library.status_code == 200
        project_entries = [doc for doc in library.json() if doc["kind"] == "project_procedure"]
        assert len(project_entries) == 200
        first = response.json()[0]
        assert first["procedure_id"] == procedure_id
        source = client.get(first["source_url"])
        assert source.status_code == 200
        assert source.text.startswith(f"# {procedure_id}:")
