"""Read-only presentation of frozen evaluation artifacts; no evaluator imports."""
from functools import lru_cache
import hashlib
import json

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from .config import ROOT

DIRECTORY = ROOT / 'evaluation' / 'saved'
REFERENCE = ROOT / 'evaluation' / 'reference'
router = APIRouter(prefix='/api/evaluation', tags=['Saved evaluation'])
SOURCES = {'scorer': 'astraguard/eps_golden.py',
           'runner': 'astraguard/eps_golden_evaluation.py',
           'builder': 'scripts/build_eps_golden.py'}


def read_json(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError) as error:
        raise HTTPException(503, 'Saved evaluation artifact is unavailable or invalid.') from error


@lru_cache(maxsize=8)
def check_file(path, expected, size, modified):
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise HTTPException(503, 'Saved evaluation checksum mismatch.')
    return path


def verified_file(path, checksum):
    try:
        info = path.stat()
        return check_file(path, checksum, info.st_size, info.st_mtime_ns)
    except OSError as error:
        raise HTTPException(503, 'Saved evaluation file is unavailable.') from error


@router.get('/summary')
def summary():
    return read_json(DIRECTORY / 'summary.json')


@lru_cache(maxsize=4)
def load_cases(path, checksum, size, modified):
    verified_file(path, checksum)
    return read_json(path)['cases']


def cases_data():
    metadata = summary()
    path = ROOT / 'benchmarks' / (metadata['manifest'] + '.json')
    try:
        info = path.stat()
    except OSError as error:
        raise HTTPException(503, 'Golden case definitions are unavailable.') from error
    return load_cases(path, metadata['manifest_sha256'], info.st_size, info.st_mtime_ns)


@router.get('/cases')
def cases():
    return [{'case_id':case['case_id'], 'scenario':case['config']['scenario'],
             'source_id':case['config']['source_id'],
             'diagnoses':case['expected']['diagnoses'], 'review_status':case['review_status']}
            for case in cases_data()]


@router.get('/cases/{case_id}')
def case(case_id: str):
    value = next((value for value in cases_data() if value['case_id'] == case_id), None)
    if value is None:
        raise HTTPException(404, 'Unknown golden case.')
    return value


@router.get('/report')
def report(download: bool = False):
    path = verified_file(DIRECTORY / 'report.html', summary()['html_sha256'])
    headers = {'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'self'; base-uri 'none'; form-action 'none'"}
    return FileResponse(path, media_type='text/html',
                        filename='astraguard-saved-evaluation.html' if download else None,
                        headers=headers)


@router.get('/evidence')
def evidence():
    path = verified_file(DIRECTORY / 'evidence.json.gz', summary()['evidence_gzip_sha256'])
    return FileResponse(path, media_type='application/gzip', filename='astraguard-evaluation-evidence.json.gz')


@router.get('/manifest')
def manifest():
    metadata = summary()
    path = ROOT / 'benchmarks' / (metadata['manifest'] + '.json')
    verified_file(path, metadata['manifest_sha256'])
    return FileResponse(path, media_type='application/json', filename=path.name)


@router.get('/source/{name}')
def source(name: str):
    if name not in SOURCES:
        raise HTTPException(404, 'Unknown evaluation source.')
    return FileResponse(REFERENCE / SOURCES[name], media_type='text/plain')
