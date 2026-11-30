"""No cloud key/network required: verify opt-in, payload boundaries and failure handling."""
from contextlib import contextmanager
import json
from types import SimpleNamespace
from astraguard import observability as obs
from astraguard.eps_backend import EPSReplay
from astraguard.eps_investigation import investigate


def configure(monkeypatch,enabled='true'):
    monkeypatch.setenv('LANGSMITH_TRACING',enabled)
    monkeypatch.setenv('LANGSMITH_API_KEY','private-test-value-not-for-payloads')
    monkeypatch.setenv('LANGSMITH_AGENT_ID','astraguard-eps')
    monkeypatch.setenv('LANGSMITH_AGENT_ENVIRONMENT','local')
    monkeypatch.delenv('LANGSMITH_PROJECT',raising=False)


def test_tracing_requires_explicit_opt_in_and_key(monkeypatch):
    configure(monkeypatch,'false')
    assert not obs.tracing_status()['enabled']
    monkeypatch.setenv('LANGSMITH_TRACING','true');monkeypatch.delenv('LANGSMITH_API_KEY')
    assert not obs.tracing_status()['enabled']
    assert obs.tracing_status()['configuration_error']=='LANGSMITH_API_KEY is missing.'


def test_conflicting_destinations_are_reported_without_exposing_key(monkeypatch):
    configure(monkeypatch);monkeypatch.setenv('LANGSMITH_PROJECT','old-project')
    status=obs.tracing_status()
    assert not status['enabled'] and status['configuration_error']
    assert 'private-test-value' not in json.dumps(status)


def test_disabled_tracing_creates_no_sdk_runs(monkeypatch):
    configure(monkeypatch,'false')
    def forbidden(*a,**k):raise AssertionError('Disabled tracing cannot create a run')
    monkeypatch.setattr(obs,'trace',forbidden)
    with obs.span('disabled',inputs={}) as run:assert run is None

def test_explicit_outer_opt_out_is_respected_even_when_env_enables_tracing(monkeypatch):
    from langsmith import tracing_context
    configure(monkeypatch)
    def forbidden(*a,**k):raise AssertionError('Outer tracing opt-out must be respected')
    monkeypatch.setattr(obs,'trace',forbidden)
    with tracing_context(enabled=False):
        with obs.span('offline evaluation',inputs={}) as run:assert run is None


def test_investigation_spans_only_observed_data_and_have_parent_child_relationship(monkeypatch):
    configure(monkeypatch)
    stack=[];runs=[]
    @contextmanager
    def fake_trace(name,**kwargs):
        run=SimpleNamespace(id=str(len(runs)),name=name,parent=stack[-1].name if stack else None,**kwargs)
        run.end=lambda *,outputs:setattr(run,'outputs',outputs)
        runs.append(run);stack.append(run)
        try:yield run
        finally:stack.pop()
    monkeypatch.setattr(obs,'trace',fake_trace)
    replay=EPSReplay({'scenario':'open_circuit','source_id':'TSURU_2021-04-20','seed':42,'initial_time_s':1800})
    result=investigate(replay,replay.detect(),'rules')
    assert result['langsmith_trace_id']=='0'
    assert runs[0].name=='AstraGuard EPS investigation'
    assert any(r.name=='search_procedures' and r.run_type=='retriever' for r in runs)
    assert any(r.name=='Independent plan validation' for r in runs)
    assert all(r.parent==runs[0].name for r in runs[1:])
    serialized=json.dumps([{'inputs':r.inputs,'outputs':r.outputs} for r in runs])
    for forbidden in ['"scenario":','"seed":','"truth":','"original":','private-test-value-not-for-payloads']:
        assert forbidden not in serialized
    assert 'EPS-PANEL-OPEN-CIRCUIT' in serialized
    assert result['validation']['valid']


def test_trace_setup_failure_does_not_prevent_application_work(monkeypatch):
    configure(monkeypatch)
    def broken(*a,**k):raise RuntimeError('simulated logging setup failure')
    monkeypatch.setattr(obs,'trace',broken)
    with obs.span('test',inputs={}) as run:
        assert run is None
        computed=2+2
    assert computed==4
