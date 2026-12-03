from pathlib import Path
"""Read-only presentation and export of saved EPS evaluations.

This module deliberately lives outside the evaluation's eps_*.py fingerprint.
It never starts trials, reconciles journals, or edits saved reports.
"""
from html import escape
import json
import re

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, HTMLResponse

from .config import ROOT
from . import eps_golden_dashboard as golden
from .eps_golden_evaluation import EvaluationProfile, mode_status, provenance, validate_artifacts
from .eps_golden_catalog import ALL_STAGE
from .golden_suite import read_suite
from .golden_resolution import available_resolutions, read_resolution, metadata as resolution_metadata

router = APIRouter(prefix='/api/golden/reporting')


def mapping(value):
    return value if isinstance(value, dict) else {}


def text(value):
    if value is None:
        return 'Not recorded'
    if isinstance(value, bool):
        return 'Yes' if value else 'No'
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, indent=2)
    return str(value)


def esc(value):
    return escape(text(value), quote=True)


def status(row):
    if row is None:
        return 'unattempted'
    if row.get('error_type'):
        return 'error'
    return 'passed' if row.get('task_success') is True else 'failed'


LABELS = {'passed':'Passed', 'failed':'Failed checks', 'error':'Execution error', 'unattempted':'Not attempted'}


class ReportReader:
    def __init__(self):
        self.store = golden.dashboard
        self.manifests = {}
        self.identities = {}
        self.artifacts = {}

    def manifest(self, name):
        if name not in self.manifests:
            self.manifests[name] = self.store.manifest(name)
        return self.manifests[name]

    def load(self, filename):
        report = self.store.report(filename)
        planned = report['planned_case_ids']
        if any(not isinstance(case_id, str) for case_id in planned):
            raise ValueError('Malformed planned case IDs')
        if len(planned) != len(set(planned)):
            raise ValueError('Duplicate planned case IDs')
        for row in report['rows']:
            if not isinstance(row.get('task_success'), bool) or (row.get('error_type') and row['task_success']):
                raise ValueError('Malformed case success status')
        try:
            summary = mode_status(report['rows'], planned)
        except (TypeError, AttributeError) as error:
            raise ValueError('Malformed report measurements') from error
        if summary['status'] == 'incompatible':
            raise ValueError('Duplicate or unexpected case results')
        return report

    def references(self, report):
        try:
            manifest, checksum = self.manifest(report['manifest'])
            if checksum == report.get('manifest_sha256'):
                return {case.case_id:case.model_dump() for case in manifest.cases}
        except (ValueError, OSError):
            pass
        return {}

    def compatibility(self, report):
        try:
            manifest, checksum = self.manifest(report['manifest'])
            if checksum != report.get('manifest_sha256'):
                return 'historical', 'The saved manifest differs from the available reference.'
            if report['manifest'] not in self.artifacts:
                try:
                    validate_artifacts(manifest, self.store.root)
                    self.artifacts[report['manifest']] = None
                except ValueError as error:
                    self.artifacts[report['manifest']] = str(error)
            if self.artifacts[report['manifest']]:
                return 'historical', self.artifacts[report['manifest']]
            ids = set(report['planned_case_ids'])
            available = {case.case_id for case in manifest.cases}
            if not ids <= available or (report.get('scope') == 'full' and ids != available):
                return 'historical', 'Saved coverage differs from the current test set.'
            profile = EvaluationProfile.model_validate(report['profile'])
            key = (report['mode'], profile.retrieval_method)
            if key not in self.identities:
                self.identities[key] = provenance(profile, report['mode'])
            if report.get('provenance') != self.identities[key]:
                return 'historical', 'Code, dependencies, provider, or evaluation settings differ.'
            return 'current', 'Matches the current artifacts and evaluation configuration.'
        except (ValueError, KeyError, OSError):
            return 'historical', 'Current evaluation configuration could not be verified.'

    def metadata(self, filename, report):
        summary = mode_status(report['rows'], report['planned_case_ids'])
        summary['failed'] = summary['attempted'] - summary['passed'] - summary['errors']
        compatibility, reason = self.compatibility(report)
        return {**{key:report.get(key) for key in ('run_id','manifest','mode','scope','status',
            'created_utc','updated_utc','profile','review_status','blocker')},
            'filename':filename, 'summary':summary, 'compatibility':compatibility,
            'compatibility_reason':reason, 'provider':mapping(report.get('provenance')).get('provider', {})}

    def overview(self, filename):
        report = self.load(filename)
        references = self.references(report)
        rows = {row['case_id']:row for row in report['rows']}
        cases = []
        for case_id in report['planned_case_ids']:
            row = rows.get(case_id)
            plan = mapping(mapping((row or {}).get('investigation')).get('plan'))
            config = mapping(references.get(case_id, {}).get('config'))
            cases.append({'case_id':case_id, 'status':status(row),
                'scenario':config.get('scenario'), 'source_id':config.get('source_id'),
                'diagnosis':plan.get('diagnosis'), 'outcome':(row or {}).get('outcome'),
                'latency_ms':(row or {}).get('latency_ms'),
                'failure_reasons':(row or {}).get('failure_reasons', []),
                'error_type':(row or {}).get('error_type')})
        return {**self.metadata(filename, report), 'cases':cases}


def details(title, value):
    return f'<details><summary>{esc(title)}</summary><pre>{esc(value)}</pre></details>'


def fields(items):
    return '<dl class="report-fields">' + ''.join(
        f'<div><dt>{esc(label)}</dt><dd>{esc(value)}</dd></div>' for label,value in items) + '</dl>'


def case_html(case_id, reference, row, *, include_raw=True):
    state = status(row)
    expected = mapping((reference or {}).get('expected'))
    investigation = mapping((row or {}).get('investigation'))
    plan = mapping(investigation.get('plan'))
    expected_target = expected.get('targets')
    observed_target = plan.get('target_channel')
    if observed_target is None and plan:
        if expected_target:
            observed_target = 'Missing required target'
        elif expected_target == [] and 'target_channel' in plan:
            observed_target = 'Not applicable — no target required'
    expected_diagnosis = expected.get('diagnoses')
    if expected_diagnosis == ['unknown']:
        expected_diagnosis = 'Insufficient evidence — escalation expected'
    observed_diagnosis = plan.get('diagnosis')
    if observed_diagnosis == 'unknown':
        observed_diagnosis = 'Unknown — insufficient evidence'
    html = f'<article class="report-document"><h2>{esc(case_id)}</h2><span class="report-badge {state}">{LABELS[state]}</span>'
    html += '<h3>Test configuration</h3>'
    html += fields(mapping(reference.get('config')).items()) if reference else '<p>Reference unavailable: the saved manifest does not match the available reference.</p>'
    if row and row.get('error_type'):
        html += f'<p class="report-alert">{esc(row["error_type"])}: {esc(row.get("error_message", "Execution failed before a complete result was recorded."))}</p>'
    html += '<h3>Expected and observed behavior</h3><div class="report-scroll"><table><thead><tr><th>Check</th><th>Expected</th><th>Observed</th></tr></thead><tbody>'
    for label, want, got in (
        ('Diagnosis', expected_diagnosis, observed_diagnosis),
        ('Actions', 'No action expected' if expected.get('action_plans') == [[]] else expected.get('action_plans'),
                    'No action' if plan.get('actions') == [] else plan.get('actions')),
        ('Target', 'Not applicable — no target required' if expected_target == [] else expected_target, observed_target),
        ('Escalation', expected.get('escalation_required'), plan.get('escalation_required')),
        ('Outcome', expected.get('outcome'), (row or {}).get('outcome')),
        ('Procedures', expected.get('procedures'), plan.get('procedure_ids'))):
        html += f'<tr><th>{label}</th><td>{esc(want) if reference else "Reference unavailable"}</td><td>{esc(got) if row else "Not attempted"}</td></tr>'
    html += '</tbody></table></div>'
    if plan.get('summary'):
        html += f'<h3>Investigation summary</h3><p>{esc(plan["summary"])}</p>'
    checks = mapping((row or {}).get('checks'))
    if checks:
        html += '<h3>Individual checks</h3><ul class="report-checks">'
        for name, passed in checks.items():
            label = 'Pass' if passed is True else 'Fail' if passed is False else 'Not recorded'
            html += f'<li><strong>{label}</strong> {esc(name.replace("_", " "))}</li>'
        html += '</ul>'
    if row:
        usage = mapping(investigation.get('token_usage'))
        html += fields([('Duration (ms)', row.get('latency_ms')), ('Input tokens', usage.get('input_tokens')),
            ('Output tokens', usage.get('output_tokens')), ('Estimated cost (USD)',
             investigation['estimated_cost_usd'] if investigation.get('estimated_cost_usd') is not None else 'Cost unavailable')])
        for title, value in [('Failure reasons',row.get('failure_reasons')), ('Retrieved evidence',investigation.get('citations')),
            ('Policy validation',investigation.get('validation')), ('Response verification',row.get('response_verification')),
            ('Detector evidence',row.get('detection')), ('Execution trace',investigation.get('trace'))]:
            if value:
                html += details(title, value)
        if include_raw:
            html += details('Raw result JSON', row)
    if reference:
        html += details('Reference evidence and label provenance', expected)
    return html + '</article>'


def document_html(reader, filename):
    report = reader.load(filename)
    meta = reader.metadata(filename, report)
    summary = meta['summary']
    references = reader.references(report)
    rows = {row['case_id']:row for row in report['rows']}
    css = (Path(__file__).resolve().parents[1] / 'web' / 'report.css').read_text()
    html = '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
    html += f'<title>AstraGuard report · {esc(report["run_id"])}</title><style>{css}</style></head><body class="report-page"><main class="report-document">'
    html += '<p class="report-eyebrow">ASTRAGUARD / EPS EVALUATION</p><h1>Test results</h1>'
    html += fields([('Test set',report['manifest']), ('Run',report['run_id']), ('Mode',report['mode']),
        ('Scope',report.get('scope')), ('Run status',report.get('status')), ('Updated',report.get('updated_utc')),
        ('Retrieval',mapping(report.get('profile')).get('retrieval_method')),
        ('Model',mapping(meta['provider']).get('model')), ('Compatibility',meta['compatibility'])])
    html += f'<p class="report-note">{esc(meta["compatibility_reason"])}</p><p class="report-note">{esc(report.get("review_status") or "Human label and evidence review pending")}</p>'
    if report.get('blocker'):
        html += f'<p class="report-alert">Run blocked: {esc(report["blocker"])}</p>'
    html += '<div class="report-metrics">' + ''.join(f'<div><span>{label}</span><strong>{summary[key]}</strong></div>'
        for key,label in [('planned','Planned'),('attempted','Attempted'),('passed','Passed'),('failed','Failed checks'),('errors','Errors'),('unattempted','Not attempted')]) + '</div>'
    rate = summary['task_success_rate']
    html += fields([('Pass rate (passed / attempted)',f'{rate:.1%}' if rate is not None else 'Not evaluated'),
        ('Known input / output tokens', f'{summary["token_usage"]["input_tokens"]} / {summary["token_usage"]["output_tokens"]}'),
        ('Trials with unknown token usage',summary['usage_unknown_trials']),('Estimated cost (USD)',
         summary['estimated_cost_usd'] if summary['estimated_cost_usd'] is not None else 'Cost unavailable')])
    html += '<h2>Case results</h2><p>Expand a case to inspect its expected behavior, checks, and evidence.</p>'
    for case_id in report['planned_case_ids']:
        row = rows.get(case_id)
        html += f'<details class="report-case"><summary>{esc(case_id)} · {LABELS[status(row)]}</summary>{case_html(case_id,references.get(case_id),row,include_raw=False)}</details>'
    html += details('Original report JSON', report)
    return html + '</main></body></html>'


def suite_metadata(reader, value):
    compatible = [reader.compatibility(report) for report in value['reports'].values()]
    current = all(state == 'current' for state, _ in compatible)
    return {'filename':value['filename'], 'run_id':value['suite_id'], 'manifest':value['manifest'],
            'mode':'all', 'scope':'suite', 'status':value['status'], 'summary':value['summary'],
            'modes':value['modes'], 'matched':value['matched'], 'profile':value['profile'],
            'created_utc':value['created_utc'], 'updated_utc':value['updated_utc'],
            'review_status':value['review_status'], 'blocker':value['blocker'],
            'compatibility':'current' if current else 'historical',
            'compatibility_reason':'Matches the current suite and all three mode configurations.' if current
                else next(reason for state, reason in compatible if state != 'current')}


def suite_document_html(value):
    css = (Path(__file__).resolve().parents[1] / 'web' / 'report.css').read_text()
    summary = value['summary']
    parts = ['<!doctype html><html lang="en"><head><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width,initial-scale=1">',
             f'<title>AstraGuard EPS Golden Suite · {esc(value["suite_id"])}</title><style>{css}</style>',
             '</head><body class="report-page"><main class="report-document">',
             '<p class="report-eyebrow">ASTRAGUARD / EPS EVALUATION</p><h1>EPS Golden Suite results</h1>',
             fields([('Unique cases',len(value['planned_case_ids'])), ('Planned executions',summary['planned']),
                     ('Suite run',value['suite_id']), ('Status',value['status']),
                     ('Updated',value['updated_utc']), ('Retrieval',value['profile']['retrieval_method'])]),
             f'<p class="report-note">{esc(value["review_status"])}</p>',
             '<div class="report-metrics">' + ''.join(
                 f'<div><span>{label}</span><strong>{summary[key]}</strong></div>' for key,label in
                 [('attempted','Attempted'),('passed','Passed'),('failed','Failed checks'),
                  ('errors','Errors'),('unattempted','Not attempted')]) + '</div>',
             '<h2>Results by mode</h2><table><thead><tr><th>Mode</th><th>Attempted / planned</th>',
             '<th>Passed</th><th>Failed checks</th><th>Errors</th><th>Matched passes / attempts</th>',
             '<th>Input / output tokens</th><th>Status</th></tr></thead><tbody>']
    for mode, counts in value['modes'].items():
        matched = value['matched'][mode]
        parts.append('<tr>' + ''.join(f'<td>{esc(item)}</td>' for item in (
            mode, f'{counts["attempted"]} / {counts["planned"]}', counts['passed'], counts['failed'],
            counts['errors'], f'{matched["passed"]} / {matched["attempted"]}',
            f'{counts["token_usage"]["input_tokens"]} / {counts["token_usage"]["output_tokens"]}', counts['status'])) + '</tr>')
    parts.append('</tbody></table>' + fields([
        ('Pass rate',f'{summary["task_success_rate"]:.1%}' if summary['task_success_rate'] is not None else 'Not evaluated'),
        ('Known input / output tokens',f'{summary["token_usage"]["input_tokens"]} / {summary["token_usage"]["output_tokens"]}'),
        ('Trials with unknown token usage',summary['usage_unknown_trials']), ('Estimated cost','Cost unavailable')]))
    if value['blocker']:
        parts.append(f'<p class="report-alert">Run blocked: {esc(value["blocker"])}</p>')
    for mode, report in value['reports'].items():
        parts.append(f'<h2>{esc(mode)} — all case results</h2>')
        parts.append(fields([('Run',report['run_id']), ('Status',report['status']),
                             ('Provider',mapping(report['provenance'].get('provider')).get('model')),
                             ('Access preflight',report.get('preflight'))]))
        rows = {row['case_id']:row for row in report['rows']}
        for case_id in value['planned_case_ids']:
            row = rows.get(case_id)
            parts.append(f'<details class="report-case"><summary>{esc(case_id)} · {esc(mode)} · {LABELS[status(row)]}</summary>'
                         + case_html(case_id,value['references'].get(case_id),row,include_raw=False) + '</details>')
    parts.append('</main></body></html>')
    return ''.join(parts)


def suite_overview(reader, value):
    result = suite_metadata(reader, value)
    cases = []
    for mode, report in value['reports'].items():
        rows = {row['case_id']:row for row in report['rows']}
        for case_id in value['planned_case_ids']:
            row = rows.get(case_id)
            config = mapping(value['references'].get(case_id, {}).get('config'))
            plan = mapping(mapping(mapping(row).get('investigation')).get('plan'))
            cases.append({'case_id':case_id, 'case_key':case_id + ':' + mode, 'mode':mode,
                'status':status(row), 'scenario':config.get('scenario'), 'source_id':config.get('source_id'),
                'diagnosis':plan.get('diagnosis'), 'outcome':mapping(row).get('outcome'),
                'latency_ms':mapping(row).get('latency_ms'), 'error_type':mapping(row).get('error_type'),
                'failure_reasons':mapping(row).get('failure_reasons',[])})
    return {**result, 'cases':cases}


def safe_call(fn, *args):
    try:
        return fn(*args)
    except FileNotFoundError as error:
        raise HTTPException(404, 'Saved report or test reference not found') from error
    except (ValueError, TypeError, KeyError, AttributeError) as error:
        raise HTTPException(422, 'Invalid saved report or test selection') from error
    except OSError as error:
        raise HTTPException(503, 'Report storage unavailable') from error


@router.get('/runs')
def list_runs(manifest: str):
    reader = ReportReader()
    safe_call(reader.manifest, manifest)
    runs, ignored = [], 0
    for path in reader.store.directory.glob('eps_golden_run_*.json'):
        try:
            report = reader.load(path.name)
            if report['manifest'] == manifest or manifest == ALL_STAGE:
                runs.append(reader.metadata(path.name, report))
        except (ValueError, TypeError, KeyError, AttributeError, OSError):
            ignored += 1
    if manifest == ALL_STAGE:
        runs.extend(resolution_metadata(value) for value in available_resolutions(reader.store.directory)
                    if value['base']['manifest'] == manifest)
        for path in reader.store.directory.glob('eps_golden_suite_*.json'):
            if not re.fullmatch(r'eps_golden_suite_[a-f0-9]{24}\.json', path.name):
                continue
            try:
                runs.append(suite_metadata(reader, read_suite(reader.store.directory, path.name)))
            except (ValueError, TypeError, KeyError, AttributeError, OSError):
                ignored += 1
    runs.sort(key=lambda report:str(report.get('updated_utc') or ''), reverse=True)
    return {'runs':runs, 'ignored_reports':ignored}


@router.get('/resolutions/{filename}')
def resolution_run(filename: str):
    value = safe_call(read_resolution, ReportReader().store.directory, filename)
    presentation = {**value['base'], 'reports':{mode:{**report, 'rows':[
        item['result'] for item in value['selected_results'] if item['mode'] == mode]}
        for mode, report in value['base']['reports'].items()}}
    overview = suite_overview(ReportReader(), presentation)
    lineage = {(item['case_id'], item['mode']):item for item in value['selected_results']}
    for row in overview['cases']:
        source = lineage[row['case_id'], row['mode']]
        row.update(source_run_id=source['source_run_id'], source_model=source['source_model'])
    return {**overview, **resolution_metadata(value)}


@router.get('/resolutions/{filename}/cases/{case_id}', response_class=HTMLResponse)
def resolution_case(filename: str, case_id: str, mode: str = 'rules'):
    value = safe_call(read_resolution, ReportReader().store.directory, filename)
    item = next((item for item in value['selected_results']
                 if item['case_id'] == case_id and item['mode'] == mode), None)
    if item is None:
        raise HTTPException(404, 'Unknown resolved case or mode')
    return fields([('Selected attempt run',item['source_run_id']), ('Selected model',item['source_model']),
                   ('Result basis','Latest-attempt resolution; not a fresh same-model benchmark.')]) + case_html(
        case_id, value['references'].get(case_id), item['result'])


@router.get('/resolutions/{filename}/html', response_class=HTMLResponse)
def resolution_html(filename: str, download: bool = False):
    value = safe_call(read_resolution, ReportReader().store.directory, filename)
    from scripts.retry_eps_errors import resolution_html as render
    html = safe_call(render, value)
    headers = {'Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"}
    if download:
        headers['Content-Disposition'] = f'attachment; filename="{filename.removesuffix(".json")}.html"'
    return HTMLResponse(html, headers=headers)


@router.get('/resolutions/{filename}/json')
def resolution_json(filename: str):
    reader = ReportReader()
    safe_call(read_resolution, reader.store.directory, filename)
    return FileResponse(reader.store.directory / filename, media_type='application/json', filename=filename)


@router.get('/suites/{filename}')
def suite_run(filename: str):
    reader = ReportReader()
    value = safe_call(read_suite, reader.store.directory, filename)
    return safe_call(suite_overview, reader, value)


@router.get('/suites/{filename}/cases/{case_id}', response_class=HTMLResponse)
def suite_case(filename: str, case_id: str, mode: str = 'rules'):
    value = safe_call(read_suite, ReportReader().store.directory, filename)
    if case_id not in value['planned_case_ids'] or mode not in value['reports']:
        raise HTTPException(404, 'Unknown suite case or mode')
    row = next((row for row in value['reports'][mode]['rows'] if row['case_id'] == case_id), None)
    return case_html(case_id, value['references'].get(case_id), row)


@router.get('/suites/{filename}/html', response_class=HTMLResponse)
def suite_html(filename: str, download: bool = False):
    value = safe_call(read_suite, ReportReader().store.directory, filename)
    html = safe_call(suite_document_html, value)
    headers = {'Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"}
    if download:
        headers['Content-Disposition'] = f'attachment; filename="{filename.removesuffix(".json")}.html"'
    return HTMLResponse(html, headers=headers)


@router.get('/suites/{filename}/json')
def suite_json(filename: str):
    reader = ReportReader()
    safe_call(read_suite, reader.store.directory, filename)
    return FileResponse(reader.store.directory / filename, media_type='application/json', filename=filename)


@router.get('/runs/{filename}')
def overview(filename: str):
    return safe_call(ReportReader().overview, filename)


@router.get('/runs/{filename}/cases/{case_id}', response_class=HTMLResponse)
def case_view(filename: str, case_id: str):
    reader = ReportReader()
    report = safe_call(reader.load, filename)
    if case_id not in report['planned_case_ids']:
        raise HTTPException(404, 'Case is not part of this saved run')
    row = next((row for row in report['rows'] if row['case_id'] == case_id), None)
    return case_html(case_id, reader.references(report).get(case_id), row)


@router.get('/tests/{manifest}/{case_id}', response_class=HTMLResponse)
def test_view(manifest: str, case_id: str):
    value, _ = safe_call(ReportReader().manifest, manifest)
    case = next((case for case in value.cases if case.case_id == case_id), None)
    if case is None:
        raise HTTPException(404, 'Unknown test case')
    return case_html(case_id, case.model_dump(), None)


@router.get('/runs/{filename}/html', response_class=HTMLResponse)
def html_report(filename: str, download: bool = False):
    html = safe_call(document_html, ReportReader(), filename)
    headers = {'Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"}
    if download:
        headers['Content-Disposition'] = f'attachment; filename="{filename.removesuffix(".json")}.html"'
    return HTMLResponse(html, headers=headers)


@router.get('/runs/{filename}/json')
def json_report(filename: str):
    reader = ReportReader()
    safe_call(reader.load, filename)
    return FileResponse(reader.store.directory / filename, media_type='application/json', filename=filename)
