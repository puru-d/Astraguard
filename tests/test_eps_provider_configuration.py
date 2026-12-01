"""Offline contracts at the real EPS client, service and retrieval boundaries."""
import copy
import json
import os
import socket

import httpx
import httpx2
import pytest

from astraguard import config, embeddings
from astraguard.eps_backend import EPSReplay
from astraguard.eps_investigation import investigate
from astraguard.eps_service import EPSIncidentService
from astraguard.store import Store


@pytest.fixture(autouse=True)
def isolated_provider_environment(monkeypatch):
    for name in tuple(os.environ):
        if name.startswith(('OPENAI_', 'EPS_CHAT_')):
            monkeypatch.delenv(name)
    monkeypatch.setenv('LANGCHAIN_TRACING_V2', 'false')
    monkeypatch.setenv('LANGCHAIN_TRACING', 'false')

    def forbidden(*args, **kwargs):
        raise AssertionError('Unexpected network access in an offline EPS test')

    monkeypatch.setattr(socket.socket, 'connect', forbidden)
    monkeypatch.setattr(socket.socket, 'connect_ex', forbidden)
    for transport in (httpx, httpx2):
        monkeypatch.setattr(transport.HTTPTransport, 'handle_request', forbidden)
        monkeypatch.setattr(transport.AsyncHTTPTransport, 'handle_async_request', forbidden)


@pytest.fixture
def capture_http(monkeypatch):
    """Replace HTTP only: SDK parsing, agent execution and retrieval stay real."""
    requests = []

    def install(respond):
        def sender(transport):
            def send(client, request, **kwargs):
                body = json.loads(request.content)
                assert request.url.path.endswith('/responses')
                entry = {'url': str(request.url), 'headers': dict(request.headers),
                         'body': body, 'timeout': request.extensions.get('timeout')}
                try:
                    from langgraph.config import get_config
                    entry['recursion_limit'] = get_config()['recursion_limit']
                    entry['max_concurrency'] = get_config().get('max_concurrency')
                except RuntimeError:
                    pass
                requests.append(entry)
                status, payload = respond(body, len(requests))
                return transport.Response(status, json=payload, request=request,
                                          headers={'retry-after-ms': '1'})
            return send

        for transport in (httpx, httpx2):
            monkeypatch.setattr(transport.HTTPTransport, 'handle_request', sender(transport))
        return requests

    return install


def replay():
    return EPSReplay({'scenario': 'control', 'source_id': 'TSURU_2021-04-20',
                      'seed': 42, 'initial_time_s': 1800})


def plan(*, invalid=False):
    return {'diagnosis': 'normal', 'summary': 'Monitor the measured EPS channels.',
            'hypotheses': [{'cause': 'normal', 'supporting_evidence': [],
                            'contradicting_evidence': []}],
            'procedure_ids': ['EPS-OPS-UNKNOWN'],
            'evidence_ids': ['invented-chunk' if invalid else 'EPS-OPS-UNKNOWN-C000'],
            'actions': [], 'target_channel': None, 'escalation_required': False,
            'missing_evidence': []}


def response(body, number, *, invalid=False, tool_call=False):
    if tool_call:
        output = [{'type': 'function_call', 'id': f'fc_{number}',
                   'call_id': f'call_{number}', 'name': 'search_procedures',
                   'arguments': json.dumps({'query': 'EPS-OPS-UNKNOWN insufficient evidence'}),
                   'status': 'completed'}]
    else:
        output = [{'type': 'message', 'id': f'msg_{number}', 'role': 'assistant',
                   'status': 'completed', 'content': [{'type': 'output_text',
                   'text': json.dumps(plan(invalid=invalid)), 'annotations': []}]}]
    return 200, {'id': f'resp_{number}', 'object': 'response', 'created_at': 1795996800,
                 'status': 'completed', 'error': None, 'incomplete_details': None,
                 'model': body['model'], 'output': output,
                 'parallel_tool_calls': False, 'tool_choice': 'auto', 'tools': [],
                 'usage': {'input_tokens': 17, 'output_tokens': 9, 'total_tokens': 26,
                           'input_tokens_details': {'cached_tokens': 0},
                           'output_tokens_details': {'reasoning_tokens': 0}}}


@pytest.mark.parametrize('settings,options,model,configured', [
    ({}, {'base_url': 'https://api.openai.com/v1'}, 'gpt-4.1-mini', False),
    ({'OPENAI_API_KEY': 'test-default-key'},
     {'base_url': 'https://api.openai.com/v1', 'api_key': 'test-default-key'},
     'gpt-4.1-mini', True),
    ({'OPENAI_BASE_URL': 'https://openai.invalid/v1', 'OPENAI_API_BASE': 'https://legacy.invalid/v1',
      'OPENAI_API_KEY': 'test-global-key', 'OPENAI_MODEL': 'global-model',
      'OPENAI_REASONING_EFFORT': 'low'},
     {'base_url': 'https://openai.invalid/v1', 'api_key': 'test-global-key', 'reasoning_effort': 'low'},
     'global-model', True),
    ({'OPENAI_API_BASE': 'https://legacy.invalid/v1'},
     {'base_url': 'https://legacy.invalid/v1'}, 'gpt-4.1-mini', False),
    ({'EPS_CHAT_BASE_URL': 'https://gateway.invalid/v1', 'EPS_CHAT_API_KEY': 'test-chat-key',
      'EPS_CHAT_MODEL': 'gateway-model', 'EPS_CHAT_REASONING_EFFORT': 'high',
      'OPENAI_BASE_URL': 'https://embedding.invalid/v1', 'OPENAI_API_KEY': 'test-embedding-key',
      'OPENAI_MODEL': 'global-model', 'OPENAI_REASONING_EFFORT': 'low'},
     {'base_url': 'https://gateway.invalid/v1', 'api_key': 'test-chat-key', 'reasoning_effort': 'high'},
     'gateway-model', True),
    ({'EPS_CHAT_API_KEY': 'test-chat-key'},
     {'base_url': 'https://api.openai.com/v1', 'api_key': 'test-chat-key'}, 'gpt-4.1-mini', True),
    ({'EPS_CHAT_BASE_URL': '', 'EPS_CHAT_API_KEY': '', 'EPS_CHAT_MODEL': '',
      'EPS_CHAT_REASONING_EFFORT': '', 'OPENAI_API_KEY': 'test-global-key',
      'OPENAI_MODEL': 'global-model'},
     {'base_url': 'https://api.openai.com/v1', 'api_key': 'test-global-key'}, 'global-model', True),
])
def test_chat_precedence_defaults_and_no_environment_mutation(monkeypatch, settings, options, model, configured):
    for name, value in settings.items():
        monkeypatch.setenv(name, value)
    before = dict(os.environ)
    assert config.chat_options() == options
    assert config.chat_model() == model
    assert config.chat_configured() is configured
    assert [name for name in before.keys() | os.environ.keys()
            if before.get(name) != os.environ.get(name)] == []


@pytest.mark.parametrize('url,provider', [
    ('https://private-user:private-password@Gateway.Invalid:8443/private-path?key=private-query#private-fragment',
     'gateway.invalid'),
    ('https://[invalid-private-path', None),
])
def test_chat_metadata_has_only_public_provider_identity(monkeypatch, url, provider):
    monkeypatch.setenv('EPS_CHAT_BASE_URL', url)
    monkeypatch.setenv('EPS_CHAT_API_KEY', 'private-chat-key')
    monkeypatch.setenv('EPS_CHAT_MODEL', 'gateway-model')
    monkeypatch.setenv('EPS_CHAT_REASONING_EFFORT', 'high')
    assert config.chat_metadata() == {'model': 'gateway-model', 'provider': provider,
                                      'reasoning_effort': 'high'}


def test_default_chat_metadata_omits_unset_reasoning_effort():
    assert config.chat_metadata() == {'model': 'gpt-4.1-mini', 'provider': 'api.openai.com'}


def assert_strict_eps_request(request):
    body = request['body']
    assert body['max_output_tokens'] == 3000
    assert request['timeout'] == {'connect': 60, 'read': 60, 'write': 60, 'pool': 60}
    schema_format = body['text']['format']
    assert schema_format['type'] == 'json_schema'
    assert schema_format['name'] == 'EPSPlan'
    assert schema_format['strict'] is True
    schema = schema_format['schema']
    assert schema['additionalProperties'] is False
    assert set(schema['required']) == {
        'diagnosis', 'summary', 'hypotheses', 'procedure_ids', 'evidence_ids',
        'actions', 'target_channel', 'escalation_required', 'missing_evidence',
    }
    assert schema['properties']['actions']['maxItems'] == 1
    assert schema['properties']['actions']['items']['enum'] == [
        'derate_panel', 'reset_sensor', 'shed_loads', 'reduce_thermal_load',
        'disable_heater', 'review_power_path',
    ]
    assert schema['properties']['target_channel']['anyOf'] == [{'type': 'string'}, {'type': 'null'}]


@pytest.mark.parametrize('mode', ['rag', 'agent'])
@pytest.mark.parametrize('gateway', [False, True])
def test_real_chat_requests_use_isolated_provider_and_strict_eps_schema(monkeypatch, capture_http, mode, gateway):
    monkeypatch.setenv('OPENAI_API_KEY', 'test-openai-key')
    if gateway:
        monkeypatch.setenv('OPENAI_BASE_URL', 'https://embedding.invalid/v1')
        monkeypatch.setenv('OPENAI_MODEL', 'embedding-environment-model')
        monkeypatch.setenv('EPS_CHAT_BASE_URL', 'https://gateway.invalid/v1')
        monkeypatch.setenv('EPS_CHAT_API_KEY', 'test-gateway-key')
        monkeypatch.setenv('EPS_CHAT_MODEL', 'gateway-eps-model')
        monkeypatch.setenv('EPS_CHAT_REASONING_EFFORT', 'high')
    before = dict(os.environ)
    index_before = copy.deepcopy(embeddings.load_index()[1])
    requests = capture_http(lambda body, n: response(body, n, tool_call=(mode == 'agent' and n == 1)))
    observed = replay()
    result = investigate(observed, observed.detect(), mode)
    assert result['validation']['valid'] is True
    assert result['plan']['diagnosis'] == 'normal'
    assert len(requests) == (2 if mode == 'agent' else 1)
    for request in requests:
        assert_strict_eps_request(request)
        assert request['url'] == ('https://gateway.invalid/v1/responses' if gateway
                                  else 'https://api.openai.com/v1/responses')
        assert request['headers']['authorization'] == ('Bearer test-gateway-key' if gateway
                                                       else 'Bearer test-openai-key')
        assert request['body']['model'] == ('gateway-eps-model' if gateway else 'gpt-4.1-mini')
        if gateway:
            assert request['body']['reasoning'] == {'effort': 'high'}
        else:
            assert 'reasoning' not in request['body']
        if mode == 'agent':
            assert request['recursion_limit'] == 24
            tool_names = {tool['name'] for tool in request['body']['tools']}
            assert 'search_procedures' in tool_names
            assert not tool_names & {'EPSPlan', 'task', 'execute', 'write_file', 'read_file'}
    searches = [step for step in result['trace'] if step['tool'] == 'search_procedures']
    assert searches and all(step['result']['retrieval_method'] == 'lexical' for step in searches)
    assert all(len(step['result']['chunks']) == 6 for step in searches)
    assert [name for name in before.keys() | os.environ.keys()
            if before.get(name) != os.environ.get(name)] == []
    assert embeddings.load_index()[1] == index_before


def test_live_chat_accepts_eps_key_without_an_embedding_key(monkeypatch, capture_http):
    monkeypatch.setenv('EPS_CHAT_API_KEY', 'test-chat-only-key')
    requests = capture_http(response)
    observed = replay()
    assert investigate(observed, observed.detect(), 'rag')['validation']['valid'] is True
    assert requests[0]['headers']['authorization'] == 'Bearer test-chat-only-key'
    assert 'OPENAI_API_KEY' not in os.environ


def test_missing_chat_key_fails_before_http():
    observed = replay()
    with pytest.raises(RuntimeError, match='EPS_CHAT_API_KEY.*OPENAI_API_KEY'):
        investigate(observed, observed.detect(), 'rag')


@pytest.mark.parametrize('mode', ['rag', 'agent'])
@pytest.mark.parametrize('repair_valid', [False, True])
def test_policy_feedback_makes_at_most_one_strict_revision(monkeypatch, capture_http, mode, repair_valid):
    monkeypatch.setenv('OPENAI_API_KEY', 'test-openai-key')
    initial_call = 2 if mode == 'agent' else 1
    requests = capture_http(lambda body, n: response(
        body, n, tool_call=(mode == 'agent' and n == 1),
        invalid=(n == initial_call or not repair_valid)))
    observed = replay()
    result = investigate(observed, observed.detect(), mode)
    assert len(requests) == initial_call + 1
    assert result['validation']['valid'] is repair_valid
    assert len([step for step in result['trace'] if step['tool'] == 'policy_feedback_revision']) == 1
    for request in requests:
        assert_strict_eps_request(request)
    feedback = json.dumps(requests[-1]['body']['input'])
    assert 'policy_violations' in feedback and 'invented-chunk' in feedback
    assert result['token_usage'] == ({'input_tokens': 51, 'output_tokens': 27} if mode == 'agent'
                                     else {'input_tokens': 34, 'output_tokens': 18})


@pytest.mark.parametrize('mode', ['rag', 'agent'])
@pytest.mark.parametrize('missing_position', ['first', 'revision'])
def test_any_paid_response_without_usage_makes_totals_unknown(monkeypatch, capture_http, mode, missing_position):
    monkeypatch.setenv('OPENAI_API_KEY', 'test-openai-key')
    initial_call = 2 if mode == 'agent' else 1
    missing_call = 1 if missing_position == 'first' else initial_call + 1

    def respond(body, number):
        status, payload = response(body, number, invalid=(number == initial_call),
                                   tool_call=(mode == 'agent' and number == 1))
        if number == missing_call:
            payload.pop('usage')
        return status, payload

    requests = capture_http(respond)
    observed = replay()
    result = investigate(observed, observed.detect(), mode)
    assert len(requests) == initial_call + 1
    assert result['validation']['valid'] is True
    assert result['token_usage'] == {'input_tokens': None, 'output_tokens': None}


@pytest.mark.parametrize('mode', ['rag', 'agent'])
@pytest.mark.parametrize('invalid_position', ['first', 'revision'])
@pytest.mark.parametrize('invalid_usage', [
    {},
    {'input_tokens': 17},
    {'output_tokens': 9},
    {'input_tokens': None, 'output_tokens': 9},
    {'input_tokens': 17, 'output_tokens': None},
    {'input_tokens': -1, 'output_tokens': 9, 'total_tokens': 8},
    {'input_tokens': 17, 'output_tokens': -1, 'total_tokens': 16},
    {'input_tokens': 17, 'output_tokens': 9, 'total_tokens': -1},
    {'input_tokens': True, 'output_tokens': 9, 'total_tokens': 10},
    {'input_tokens': 17, 'output_tokens': 1.5, 'total_tokens': 18.5},
], ids=['empty', 'missing-output', 'missing-input', 'null-input', 'null-output',
        'negative-input', 'negative-output', 'negative-total', 'boolean-input', 'fractional-output'])
def test_incomplete_or_invalid_paid_usage_is_unknown_before_adapter_normalization(
        monkeypatch, capture_http, mode, invalid_position, invalid_usage):
    monkeypatch.setenv('OPENAI_API_KEY', 'test-openai-key')
    initial_call = 2 if mode == 'agent' else 1
    invalid_call = 1 if invalid_position == 'first' else initial_call + 1

    def respond(body, number):
        status, payload = response(body, number, invalid=(number == initial_call),
                                   tool_call=(mode == 'agent' and number == 1))
        if number == invalid_call:
            payload['usage'] = invalid_usage
        return status, payload

    requests = capture_http(respond)
    observed = replay()
    result = investigate(observed, observed.detect(), mode)
    assert len(requests) == initial_call + 1
    assert result['validation']['valid'] is True
    assert result['token_usage'] == {'input_tokens': None, 'output_tokens': None}


@pytest.mark.parametrize('mode', ['rag', 'agent'])
@pytest.mark.parametrize('usage', [
    {'input_tokens': 0, 'output_tokens': 0, 'total_tokens': 0},
    {'input_tokens': 17, 'output_tokens': 9},
], ids=['explicit-zero', 'known-counts-without-total'])
def test_valid_paid_usage_preserves_explicit_zero_and_known_counts(monkeypatch, capture_http, mode, usage):
    monkeypatch.setenv('OPENAI_API_KEY', 'test-openai-key')

    def respond(body, number):
        status, payload = response(body, number, tool_call=(mode == 'agent' and number == 1))
        payload['usage'] = usage
        return status, payload

    requests = capture_http(respond)
    observed = replay()
    result = investigate(observed, observed.detect(), mode)
    assert len(requests) == (2 if mode == 'agent' else 1)
    assert result['validation']['valid'] is True
    if usage['input_tokens'] == 0:
        assert result['token_usage'] == {'input_tokens': 0, 'output_tokens': 0}
    else:
        assert result['token_usage'] == ({'input_tokens': 34, 'output_tokens': 18} if mode == 'agent'
                                         else {'input_tokens': 17, 'output_tokens': 9})


def test_rules_usage_remains_known_zero():
    observed = replay()
    result = investigate(observed, observed.detect(), 'rules')
    assert result['token_usage'] == {'input_tokens': 0, 'output_tokens': 0}


def test_provider_errors_retry_once_only(monkeypatch, capture_http):
    from openai import InternalServerError
    monkeypatch.setenv('OPENAI_API_KEY', 'test-openai-key')
    requests = capture_http(lambda body, n: (500, {'error': {'message': 'test outage',
                                                           'type': 'server_error'}}))
    observed = replay()
    with pytest.raises(InternalServerError):
        investigate(observed, observed.detect(), 'rag')
    assert len(requests) == 2
    assert [request['headers']['x-stainless-retry-count'] for request in requests] == ['0', '1']


def test_agent_tool_loop_stays_within_model_and_graph_budgets(monkeypatch, capture_http):
    from langchain.agents.middleware.model_call_limit import ModelCallLimitExceededError
    from langgraph.errors import GraphRecursionError
    monkeypatch.setenv('OPENAI_API_KEY', 'test-openai-key')
    requests = capture_http(lambda body, n: response(body, n, tool_call=True))
    observed = replay()
    with pytest.raises((ModelCallLimitExceededError, GraphRecursionError)) as error:
        investigate(observed, observed.detect(), 'agent')
    assert 0 < len(requests) <= 8
    assert all(request['recursion_limit'] == 24 for request in requests)
    assert all(request['max_concurrency'] == 1 for request in requests)
    if isinstance(error.value, ModelCallLimitExceededError):
        assert error.value.run_limit == 8
        assert len(requests) == 8
    else:
        assert 'Recursion limit of 24 reached' in str(error.value)


@pytest.mark.parametrize('mode', ['rules', 'rag', 'agent'])
def test_service_lexical_profile_overrides_global_semantic_without_mutation(monkeypatch, tmp_path, capture_http, mode):
    monkeypatch.setenv('OPENAI_API_KEY', 'test-openai-key')
    monkeypatch.setenv('EPS_RETRIEVAL_MODE', 'semantic')
    monkeypatch.setattr(embeddings, 'DIRECTORY', tmp_path / 'missing-index')
    capture_http(lambda body, n: response(body, n, tool_call=(mode == 'agent' and n == 1)))
    service = EPSIncidentService(Store(tmp_path / 'eps.sqlite'), retrieval_method='lexical',
                                 allow_retrieval_fallback=False)
    record = service.create({'scenario': 'control', 'source_id': 'TSURU_2021-04-20',
                             'seed': 42, 'initial_time_s': 1800})
    result = service.investigate(record['id'], mode)
    assert result['status'] == 'monitoring'
    assert result['investigation']['citations']
    assert all(chunk['retrieval_method'] == 'lexical' for chunk in result['investigation']['citations'])
    assert os.environ['EPS_RETRIEVAL_MODE'] == 'semantic'


@pytest.mark.parametrize('method', ['semantic', 'hybrid'])
@pytest.mark.parametrize('fallback', [False, True])
def test_service_retrieval_profile_controls_real_fallback(monkeypatch, tmp_path, method, fallback):
    monkeypatch.setattr(embeddings, 'DIRECTORY', tmp_path / 'missing-index')
    service = EPSIncidentService(Store(tmp_path / 'eps.sqlite'), retrieval_method=method,
                                 allow_retrieval_fallback=fallback)
    record = service.create({'scenario': 'control', 'source_id': 'TSURU_2021-04-20',
                             'seed': 42, 'initial_time_s': 1800})
    if not fallback:
        with pytest.raises(embeddings.EmbeddingUnavailable, match='index unavailable'):
            service.investigate(record['id'], 'rules')
        assert service.store.get(record['id'])['investigation'] is None
    else:
        with pytest.warns(RuntimeWarning, match='labelled lexical fallback'):
            result = service.investigate(record['id'], 'rules')
        citations = result['investigation']['citations']
        assert citations and all(chunk['retrieval_method'] == 'lexical_fallback' for chunk in citations)
        assert all(chunk['requested_retrieval_method'] == method for chunk in citations)
    assert os.environ['EPS_RETRIEVAL_MODE'] == 'lexical'


def test_default_service_inherits_retrieval_settings_and_optional_fallback_flag(monkeypatch, tmp_path):
    monkeypatch.setenv('EPS_RETRIEVAL_MODE', 'semantic')
    monkeypatch.setattr(embeddings, 'DIRECTORY', tmp_path / 'missing-index')
    for options in ({}, {'allow_retrieval_fallback': False}):
        service = EPSIncidentService(Store(tmp_path / 'eps.sqlite'), **options)
        record = service.create({'scenario': 'control', 'source_id': 'TSURU_2021-04-20',
                                 'seed': 42, 'initial_time_s': 1800})
        if options:
            with pytest.raises(embeddings.EmbeddingUnavailable):
                service.investigate(record['id'], 'rules')
        else:
            with pytest.warns(RuntimeWarning, match='labelled lexical fallback'):
                result = service.investigate(record['id'], 'rules')
            assert all(chunk['requested_retrieval_method'] == 'semantic'
                       for chunk in result['investigation']['citations'])
    assert os.environ['EPS_RETRIEVAL_MODE'] == 'semantic'
