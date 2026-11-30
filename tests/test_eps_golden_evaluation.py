"""Attempt identity, authorization, failure accounting and real offline execution."""
import copy
import json
from types import SimpleNamespace
import pytest


def test_interrupted_claim_is_not_resubmitted(tmp_path):
    from astraguard.eps_golden_evaluation import Journal
    journal = Journal(tmp_path / 'journal.sqlite')
    case = SimpleNamespace(case_id='EPS-GOLD-00001')
    journal.claim('run', 'rag', case.case_id)
    row = journal.trial('run', case, 'rag', lambda: pytest.fail('resubmitted request'))
    assert row['error_type'] == 'InterruptedAttempt'
    assert not row['task_success']


def test_completed_claim_is_resumed_and_new_identity_runs(tmp_path):
    from astraguard.eps_golden_evaluation import Journal
    journal = Journal(tmp_path / 'journal.sqlite')
    case = SimpleNamespace(case_id='EPS-GOLD-00001')
    result = {'case_id':case.case_id, 'task_success':True, 'error_type':None}
    assert journal.trial('a', case, 'rules', lambda: result) == result
    assert journal.trial('a', case, 'rules', lambda: pytest.fail('repeated')) == result
    assert journal.trial('b', case, 'rules', lambda: {**result, 'task_success':False})['task_success'] is False


def test_failed_attempt_is_sanitized_and_not_repeated(tmp_path):
    from astraguard.eps_golden_evaluation import Journal
    journal = Journal(tmp_path / 'journal.sqlite')
    case = SimpleNamespace(case_id='EPS-GOLD-00001')
    def fail():
        raise RuntimeError('secret-token provider body')
    row = journal.trial('a', case, 'rag', fail)
    assert row['error_type'] == 'RuntimeError'
    assert 'secret-token' not in json.dumps(row)
    assert journal.trial('a', case, 'rag', lambda: pytest.fail('retry')) == row


def test_report_full_set_requires_exact_ids_and_no_duplicates():
    from astraguard.eps_golden_evaluation import mode_status
    good = {'case_id':'EPS-GOLD-00001', 'task_success':True, 'error_type':None}
    assert mode_status([good], ['EPS-GOLD-00001'])['status'] == 'complete'
    assert mode_status([good], ['EPS-GOLD-00002'])['status'] == 'incompatible'
    assert mode_status([good, good], ['EPS-GOLD-00001'])['status'] == 'incompatible'
    assert mode_status([], ['EPS-GOLD-00001'])['status'] == 'pending'


def test_shared_lock_rejects_overlap(tmp_path):
    from astraguard.eps_golden_evaluation import evaluation_lock
    with evaluation_lock(tmp_path):
        with pytest.raises(RuntimeError, match='already running'):
            with evaluation_lock(tmp_path):
                pytest.fail('overlapping worker acquired lock')


@pytest.mark.parametrize('capability', ['fcntl', 'platform'])
def test_unsupported_execution_fails_clearly_before_work(tmp_path, monkeypatch, capability):
    import astraguard.eps_golden_evaluation as module
    import sys
    if capability == 'fcntl':
        monkeypatch.setattr(module, 'fcntl', None)
    else:
        monkeypatch.setattr(sys, 'platform', 'win32')
    with pytest.raises(RuntimeError, match='Linux'):
        with module.evaluation_lock(tmp_path):
            pytest.fail('unsupported evaluation started')
    with pytest.raises(RuntimeError, match='Linux'):
        module.evaluate('eps_golden_rules_v1', directory=tmp_path, lock_held=True)
    assert not list(tmp_path.iterdir())


def test_paid_gate_prevents_model_or_embedding_calls():
    from astraguard.eps_golden_evaluation import EvaluationProfile, authorize
    authorize('rules', EvaluationProfile(), False)
    with pytest.raises(ValueError, match='paid'):
        authorize('rag', EvaluationProfile(), False)
    with pytest.raises(ValueError, match='paid'):
        authorize('rules', EvaluationProfile(retrieval_method='semantic'), False)


def test_operator_approves_actual_plan_without_reference():
    from astraguard.eps_golden_evaluation import operator_decision
    calls = []
    class Service:
        def decide(self, identifier, decision):
            calls.append((identifier, decision))
            return {'status':'not_stabilized'}
    record = {'id':'private', 'status':'awaiting_approval', 'state_version':7,
              'investigation':{'plan_id':'returned-plan'}}
    assert operator_decision(Service(), record)['status'] == 'not_stabilized'
    assert calls == [('private', {'plan_id':'returned-plan', 'state_version':7,
                                 'decision':'approve', 'operator':'evaluation operator'})]
    assert operator_decision(Service(), {'status':'blocked'}) == {'status':'blocked'}


def test_real_rules_trial_has_no_live_store_or_network(monkeypatch, tmp_path):
    import socket
    from scripts.build_eps_golden import build
    from astraguard.eps_golden_evaluation import run_case, EvaluationProfile
    from astraguard import eps_service
    manifest, _ = build(rules_count=1, paired_count=0, max_candidates=50)
    monkeypatch.setattr(socket.socket, 'connect', lambda *a: pytest.fail('network not authorized'))
    monkeypatch.setattr(eps_service, 'RUNTIME_DIR', tmp_path / 'unused-live')
    row = run_case(manifest.cases[0], 'rules', EvaluationProfile())
    assert row['case_id'] == 'EPS-GOLD-00001'
    assert row['investigation']['token_usage'] == {'input_tokens':0, 'output_tokens':0}
    assert row['outcome'] in {'mitigated','recovered','not_stabilized','monitoring','escalated','blocked'}
    assert not list((tmp_path / 'unused-live').glob('*.sqlite'))
    assert all(c['retrieval_method'] == 'lexical' for c in row['investigation']['citations'])


def test_run_identity_changes_with_inputs_profile_and_code():
    from astraguard.eps_golden_evaluation import run_identity
    base = {'source_sha256':{'test.py':'abc'}, 'retrieval_method':'lexical'}
    first = run_identity('manifest', 'rules', ['EPS-GOLD-00001'], base)
    assert first != run_identity('other', 'rules', ['EPS-GOLD-00001'], base)
    assert first != run_identity('manifest', 'rules', ['EPS-GOLD-00002'], base)
    assert first != run_identity('manifest', 'rules', ['EPS-GOLD-00001'], {**base, 'retrieval_method':'hybrid'})
    assert first != run_identity('manifest', 'rules', ['EPS-GOLD-00001'], {**base, 'source_sha256':{'test.py':'def'}})


def test_preflight_supports_configured_reasoning_without_client_argument_error(monkeypatch):
    import httpx2
    from astraguard.eps_golden_evaluation import preflight, EvaluationProfile
    monkeypatch.setenv('EPS_CHAT_API_KEY', 'test-key')
    monkeypatch.setenv('EPS_CHAT_BASE_URL', 'https://gateway.invalid/v1')
    monkeypatch.setenv('EPS_CHAT_REASONING_EFFORT', 'low')
    def send(client, request, **kwargs):
        body = json.loads(request.content)
        assert body['reasoning'] == {'effort':'low'}
        return httpx2.Response(200, request=request, json={
            'id':'resp_probe', 'object':'response', 'created_at':0, 'model':'test',
            'output':[], 'status':'completed', 'usage':{'input_tokens':2, 'output_tokens':1, 'total_tokens':3}})
    monkeypatch.setattr(httpx2.Client, 'send', send)
    assert preflight('rag', EvaluationProfile())['chat_usage'] == {'input_tokens':2, 'output_tokens':1}


def test_provider_path_changes_run_identity_without_exposing_it(monkeypatch):
    from astraguard.eps_golden_evaluation import provenance, EvaluationProfile
    monkeypatch.setenv('EPS_CHAT_BASE_URL', 'https://gateway.invalid/private-path-a')
    first = provenance(EvaluationProfile(), 'rag')
    monkeypatch.setenv('EPS_CHAT_BASE_URL', 'https://gateway.invalid/private-path-b')
    second = provenance(EvaluationProfile(), 'rag')
    assert first != second
    assert 'private-path' not in json.dumps(first)


def test_wrapped_embedding_quota_failure_stops_new_work():
    from astraguard.eps_golden_evaluation import provider_blocker
    from astraguard.embeddings import EmbeddingUnavailable
    cause = RuntimeError('redacted'); cause.code = 'insufficient_quota'
    wrapped = EmbeddingUnavailable('Embedding request failed'); wrapped.__cause__ = cause
    assert provider_blocker(wrapped)


@pytest.mark.parametrize('restored', [True, False])
def test_resume_passes_historical_blocker_and_stops_on_new_failures(tmp_path, monkeypatch, restored):
    import hashlib
    import socket
    import httpx
    import httpx2
    import astraguard.eps_golden_catalog as catalog
    from astraguard.eps_golden_evaluation import evaluate, Journal
    from scripts.build_eps_golden import build
    from test_eps_provider_configuration import response

    manifest, _ = build(rules_count=3, paired_count=0, max_candidates=50)
    path = tmp_path / 'benchmarks' / (manifest.name + '.json')
    path.parent.mkdir()
    path.write_text(manifest.model_dump_json())
    path.with_suffix('.sha256').write_text(hashlib.sha256(path.read_bytes()).hexdigest())
    monkeypatch.setattr(catalog, 'ROOT', tmp_path)
    monkeypatch.setenv('EPS_CHAT_API_KEY', 'test-key')
    monkeypatch.setenv('EPS_CHAT_BASE_URL', 'https://gateway.invalid/v1')
    monkeypatch.setenv('LANGCHAIN_TRACING_V2', 'false')
    monkeypatch.setattr(socket.socket, 'connect', lambda *a: pytest.fail('network not authorized'))
    requests = []
    blocked = True

    def sender(transport):
        def send(self, request):
            body = json.loads(request.content)
            probe = body.get('input') == 'Reply OK.'
            requests.append('probe' if probe else 'trial')
            if not probe and blocked:
                return transport.Response(403, request=request, json={
                    'error':{'message':'redacted account failure', 'code':'billing_not_active'}})
            status, payload = response(body, len(requests))
            return transport.Response(status, request=request, json=payload)
        return send

    for transport in (httpx, httpx2):
        monkeypatch.setattr(transport.HTTPTransport, 'handle_request', sender(transport))
    directory = tmp_path / 'reports'
    first = evaluate(manifest.name, 'rag', paid=True, directory=directory)
    assert first['status'] == 'blocked' and first['summary']['attempted'] == 1
    assert first['rows'][0]['provider_blocker'] is True
    blocked = not restored
    second = evaluate(manifest.name, 'rag', paid=True, directory=directory)
    assert second['run_id'] == first['run_id']
    assert second['rows'][0] == first['rows'][0]
    assert second['summary']['attempted'] == (3 if restored else 2)
    assert second['summary']['errors'] == (1 if restored else 2)
    assert second['summary']['unattempted'] == (0 if restored else 1)
    assert second['status'] == ('complete' if restored else 'blocked')
    journal = Journal(directory / 'eps_golden_journal.sqlite')
    with journal.connect() as db:
        assert db.execute('SELECT count(*) FROM trials').fetchone()[0] == second['summary']['attempted']
    if restored:
        previous_requests = list(requests)
        assert evaluate(manifest.name, 'rag', paid=True, directory=directory)['rows'] == second['rows']
        assert requests == previous_requests
