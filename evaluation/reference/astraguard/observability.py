"""Opt-in LangSmith spans with explicit inputs; never serialize replay objects."""
from contextlib import ExitStack, contextmanager
import logging
import os
from langsmith import trace, tracing_context
from langsmith.run_helpers import get_tracing_context

logger = logging.getLogger(__name__)

def tracing_status():
    requested=os.getenv('LANGSMITH_TRACING','false').strip().lower() in {'true','1','yes'}
    key_configured=bool(os.getenv('LANGSMITH_API_KEY','').strip())
    agent=os.getenv('LANGSMITH_AGENT_ID','').strip()
    project=os.getenv('LANGSMITH_PROJECT','').strip()
    conflict=bool(agent and project)
    return {'enabled':requested and key_configured and not conflict,
            'requested':requested,'api_key_configured':key_configured,
            'agent_id':agent or None,
            'environment':os.getenv('LANGSMITH_AGENT_ENVIRONMENT','local') if agent else None,
            'project':project or None,
            'configuration_error':'Use agent addressing or LANGSMITH_PROJECT, not both.' if conflict else
                'LANGSMITH_API_KEY is missing.' if requested and not key_configured else None}

@contextmanager
def span(name, *, inputs, run_type='chain', metadata=None):
    """No network when disabled. Logging setup failures must not block investigation."""
    if not tracing_status()['enabled'] or get_tracing_context().get('enabled') is False:
        with tracing_context(enabled=False):
            yield None
        return
    stack=ExitStack()
    try:
        stack.enter_context(tracing_context(enabled=True))
        run=stack.enter_context(trace(name,run_type=run_type,inputs=inputs,
            tags=['astraguard','birds-eps-v2'],metadata=metadata or {}))
    except Exception as error:
        stack.close()
        logger.warning('LangSmith span setup failed (%s); investigation continues.',type(error).__name__)
        stack=ExitStack()
        stack.enter_context(tracing_context(enabled=False))
        run=None
    with stack:
        yield run

def finish(run, outputs):
    if run is not None:
        try: run.end(outputs=outputs)
        except Exception as error:
            logger.warning('LangSmith output logging failed (%s); investigation continues.',type(error).__name__)
