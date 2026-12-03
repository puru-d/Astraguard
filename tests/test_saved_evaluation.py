import hashlib
import json
from pathlib import Path
import subprocess
import sys

from fastapi.testclient import TestClient

from astraguard import api
from astraguard.config import ROOT
from astraguard import saved_evaluation


def test_saved_routes_are_read_only_and_do_not_import_reference_evaluator(monkeypatch):
    def forbidden(*args,**kwargs):
        raise AssertionError('Saved-report browsing must never investigate or execute')
    monkeypatch.setattr(api.service,'investigate',forbidden)
    monkeypatch.setattr(api.service,'decide',forbidden)
    before=set(sys.modules)
    client=TestClient(api.app)
    result=client.get('/api/evaluation/summary')
    assert result.status_code==200
    assert result.json()['unique_cases']==385
    assert result.json()['modes']['rules']['passed']==337
    assert result.json()['modes']['rag']['passed']==263
    assert result.json()['modes']['deepagents']['passed']==127
    cases=client.get('/api/evaluation/cases').json()
    assert len(cases)==385 and all(c['review_status']=='pending' for c in cases)
    selected=client.get('/api/evaluation/cases/'+cases[0]['case_id'])
    assert selected.status_code==200 and 'evidence' in selected.json()['expected']
    assert client.get('/api/evaluation/cases/not-a-case').status_code==404
    assert client.post('/api/evaluation/summary',json={}).status_code==405
    assert client.post('/api/evaluation/evaluations',json={}).status_code==404
    assert not any('golden_evaluation' in module for module in set(sys.modules)-before)


def test_report_and_download_bytes_match_saved_provenance():
    client=TestClient(api.app);data=client.get('/api/evaluation/summary').json()
    report=client.get('/api/evaluation/report')
    assert report.status_code==200 and 'default-src' in report.headers['content-security-policy']
    assert hashlib.sha256(report.content).hexdigest()==data['html_sha256']
    assert '<script' not in report.text.lower()
    assert 'attachment' not in report.headers.get('content-disposition','')
    assert 'attachment' in client.get('/api/evaluation/report?download=true').headers['content-disposition']
    manifest=client.get('/api/evaluation/manifest')
    assert hashlib.sha256(manifest.content).hexdigest()==data['manifest_sha256']
    assert client.get('/api/evaluation/source/scorer').status_code==200
    assert client.get('/api/evaluation/source/not-allowlisted').status_code==404


def test_changed_saved_file_is_blocked(tmp_path,monkeypatch):
    metadata=json.loads((saved_evaluation.DIRECTORY/'summary.json').read_text())
    (tmp_path/'summary.json').write_text(json.dumps(metadata))
    (tmp_path/'report.html').write_text('changed')
    monkeypatch.setattr(saved_evaluation,'DIRECTORY',tmp_path)
    assert TestClient(api.app).get('/api/evaluation/report').status_code==503


def test_reference_cli_is_a_separate_entry_point_and_does_not_change_live_imports():
    from astraguard import config
    before=config.__file__
    result=subprocess.run([sys.executable,str(ROOT/'evaluation/run.py'),'suite','--help'],
                          capture_output=True,text=True,cwd=ROOT,check=True)
    assert '--paid' in result.stdout and '--retrieval-method' in result.stdout
    assert config.__file__==before and config.RUNTIME_DIR==ROOT/'data/runtime'
