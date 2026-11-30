"""Unit/integration tests stay offline even when the user's .env enables services."""
import pytest

@pytest.fixture(autouse=True)
def offline_service_defaults(monkeypatch):
    monkeypatch.setenv('LANGSMITH_TRACING','false')
    monkeypatch.setenv('EPS_RETRIEVAL_MODE','lexical')
