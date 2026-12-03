import os
from pathlib import Path
from urllib.parse import urlsplit
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[3]
load_dotenv(ROOT / ".env")
VERSION = "aurora-v1"
MODEL_DIR = ROOT / "models"
REPORT_DIR = ROOT / "evaluation" / "runs"
RUNTIME_DIR = ROOT / "data" / "runtime" / "golden_reference"


def _first_env(*names, default=None):
    return next((value for name in names if (value := os.getenv(name, '').strip())), default)


def chat_options():
    """EPS chat-only client options; never redirect the embedding environment."""
    options = {'base_url': _first_env('EPS_CHAT_BASE_URL', 'OPENAI_BASE_URL', 'OPENAI_API_BASE',
                                      default='https://api.openai.com/v1')}
    key = _first_env('EPS_CHAT_API_KEY', 'OPENAI_API_KEY')
    effort = _first_env('EPS_CHAT_REASONING_EFFORT', 'OPENAI_REASONING_EFFORT')
    if key:
        options['api_key'] = key
    if effort:
        options['reasoning_effort'] = effort
    return options


def chat_model():
    return _first_env('EPS_CHAT_MODEL', 'OPENAI_MODEL', default='gpt-4.1-mini')


def chat_configured():
    return bool(_first_env('EPS_CHAT_API_KEY', 'OPENAI_API_KEY'))


def chat_metadata():
    """Public provider identity, excluding credentials and sensitive URL parts."""
    options = chat_options()
    try:
        provider = urlsplit(options['base_url']).hostname
    except ValueError:
        provider = None
    metadata = {'model': chat_model(), 'provider': provider}
    if options.get('reasoning_effort'):
        metadata['reasoning_effort'] = options['reasoning_effort']
    return metadata
