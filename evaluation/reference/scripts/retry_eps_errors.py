"""Targeted, lineage-preserving retries; never rerun passed/reference-failed cases.

Run with python -m scripts.retry_eps_errors SUITE.json --paid --workers 8.
"""
import argparse
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from datetime import datetime, timezone
import hashlib
import json
import multiprocessing
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ''):
    sys.path.insert(0, str(ROOT))

from astraguard.config import ROOT, REPORT_DIR
from astraguard import eps_golden_evaluation as evaluation
from astraguard.eps_golden import PROTOCOL, load_manifest, summarize
from astraguard.eps_golden_catalog import manifest_path
from astraguard.golden_suite import atomic_text, read_suite
from astraguard.golden_reports import ReportReader, case_html, document_html, esc, fields, status
from scripts.build_eps_golden import atomic_json


def error_case_ids(report):
    return [row['case_id'] for row in report['rows'] if row.get('error_type')]


def resolve_rows(original, replacements):
    selected = {row['case_id']:row for row in original}
    for row in replacements:
        if row['case_id'] not in selected or not selected[row['case_id']].get('error_type'):
            raise ValueError('Only a previous execution error may be replaced by a retry')
        selected[row['case_id']] = row
    return [selected[row['case_id']] for row in original]


def resolution(base, retries, directory):
    selected, modes, sources = [], {}, {}
    original_rows = []
    retry_rows = []
    for mode, original in base['reports'].items():
        original_rows.extend(original['rows'])
        retry = retries.get(mode)
        replacements = retry['rows'] if retry else []
        retry_rows.extend(replacements)
        replacement_ids = {row['case_id'] for row in replacements}
        rows = resolve_rows(original['rows'], replacements)
        modes[mode] = evaluation.mode_status(rows, original['planned_case_ids'])
        modes[mode]['failed'] = modes[mode]['attempted'] - modes[mode]['passed'] - modes[mode]['errors']
        sources[mode] = rows
        for row in rows:
            source = retry if row['case_id'] in replacement_ids else original
            selected.append({'case_id':row['case_id'], 'mode':mode,
                'source_run_id':source['run_id'],
                'source_model':source['provenance']['provider']['model'], 'result':row})
    summary = summarize([item['result'] for item in selected])
    summary['failed'] = summary['attempted'] - summary['passed'] - summary['errors']
    all_attempts = summarize(original_rows + retry_rows)
    all_attempts['failed'] = all_attempts['attempted'] - all_attempts['passed'] - all_attempts['errors']
    value = {'protocol':'birds-eps-golden-retry-resolution-v1',
        'base_suite_file':base['filename'], 'base_suite_id':base['suite_id'],
        'updated_utc':datetime.now(timezone.utc).isoformat(),
        'status':'complete' if not summary['errors'] else 'completed_with_execution_errors',
        'limitations':['Latest-attempt resolution, not a fresh same-model benchmark.',
                      'Original and retry results retain separate model provenance; selected results may mix models.',
                      'Known token totals exclude unreported usage and preflight probes; unknown-usage trials are counted.',
                      'Human label review remains pending.'],
        'unique_cases':len(base['planned_case_ids']),
        'planned_mode_trials':sum(len(report['planned_case_ids']) for report in base['reports'].values()),
        'first_pass_summary':base['summary'], 'retry_attempted':len(retry_rows),
        'total_actual_attempts':len(original_rows) + len(retry_rows),
        'summary':summary, 'all_attempts_summary':all_attempts,
        'modes':modes, 'matched':evaluation.matched_summary(sources),
        'references':base['references'], 'original_reports':base['reports'],
        'retry_reports':retries, 'selected_results':selected}
    filename = 'eps_golden_resolution_' + base['suite_id'] + '_retry1.json'
    value['filename'] = filename
    atomic_json(Path(directory) / filename, value)
    return value


def resolution_html(value):
    css = (Path(__file__).resolve().parents[1] / 'web/report.css').read_text()
    html = '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>EPS Golden Suite — Retry Resolution</title><style>' + css + '</style></head><body><main class="report-page"><h1>EPS Golden Suite — Retry Resolution</h1>'
    html += fields([('Unique cases',value['unique_cases']),('Planned mode trials',value['planned_mode_trials']),
        ('First-pass attempts',value['first_pass_summary']['attempted']),
        ('Additional retry attempts',value['retry_attempted']),
        ('Total actual attempts',value['total_actual_attempts']),
        ('Selected passes',value['summary']['passed']),('Unresolved execution errors',value['summary']['errors']),
        ('Selected known input / output tokens',value['summary']['token_usage']),
        ('All attempts known input / output tokens',value['all_attempts_summary']['token_usage']),
        ('All attempts with unknown usage',value['all_attempts_summary']['usage_unknown_trials'])])
    html += '<p>Passed cases and completed reference-check failures were not rerun.</p>'
    html += ''.join('<p>' + esc(item) + '</p>' for item in value['limitations'])
    for item in value['selected_results']:
        row = item['result']
        html += '<details class="report-case"><summary>' + esc(item['case_id']) + ' · ' + esc(item['mode']) + ' · ' + esc(status(row)) + '</summary>'
        html += fields([('Selected attempt run',item['source_run_id']),('Selected model',item['source_model'])])
        html += case_html(item['case_id'], value['references'].get(item['case_id']), row, include_raw=False) + '</details>'
    return html + '</main></body></html>'


def retry_mode(base, original, manifest, profile, directory, workers):
    if type(workers) is not int or not 1 <= workers <= 8:
        raise ValueError('workers must be an integer between 1 and 8')
    directory = Path(directory)
    ids = error_case_ids(original)
    cases = {case.case_id:case for case in manifest.cases}
    inputs = evaluation.provenance(profile, original['mode'])
    nonce = 'execution-errors-retry1-of-' + original['run_id']
    run_id = evaluation.run_identity(base['manifest_sha256'], original['mode'], ids, inputs, nonce)
    report = {'protocol':PROTOCOL, 'run_id':run_id, 'manifest':base['manifest'],
        'manifest_sha256':base['manifest_sha256'], 'mode':original['mode'],
        'provenance':inputs, 'profile':profile.model_dump(), 'scope':'retry',
        'planned_case_ids':ids, 'rows':[], 'review_status':base['review_status'],
        'status':'running', 'created_utc':datetime.now(timezone.utc).isoformat(),
        'blocker':None, 'retry_of':original['run_id'], 'nonce':nonce,
        'selection':'Execution errors only; passed and completed reference failures skipped',
        'execution':{'workers':workers,'executor':'process','minimum_dispatch_interval_s':1,
                     'rate_limit_cooldown_s':60,
                     'driver_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}}
    filename = 'eps_golden_run_' + run_id + '.json'
    order = {case_id:index for index,case_id in enumerate(ids)}

    def save():
        report['rows'].sort(key=lambda row:order[row['case_id']])
        report['summary'] = evaluation.mode_status(report['rows'], ids)
        report['updated_utc'] = datetime.now(timezone.utc).isoformat()
        atomic_json(directory / filename, report)
        print(json.dumps({'retry':filename,'mode':report['mode'],'status':report['status'],
            'attempted':len(report['rows']),'planned':len(ids),'errors':report['summary']['errors']}), flush=True)

    journal = evaluation.Journal(directory / 'eps_golden_journal.sqlite')
    pending = any(journal.lookup(run_id, report['mode'], case_id) is None for case_id in ids)
    if pending:
        try:
            report['preflight'] = evaluation.preflight(report['mode'], profile)
        except Exception as error:
            report.update(status='blocked',blocker=type(error).__name__)
            save()
            return report
    save()
    remaining = iter(ids)
    blocked = False
    last_dispatch = 0
    cooldown_until = 0
    with ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context('spawn')) as pool:
        active = {}

        def submit():
            nonlocal last_dispatch
            case_id = next(remaining, None)
            if case_id is None:
                return
            delay = max(last_dispatch + 1, cooldown_until) - time.monotonic()
            while delay > 0:
                time.sleep(min(delay, 1))
                delay = max(last_dispatch + 1, cooldown_until) - time.monotonic()
            case = cases[case_id]
            active[pool.submit(evaluation.process_trial, journal.path, run_id, case,
                               report['mode'], profile)] = case_id
            last_dispatch = time.monotonic()

        for _ in range(min(workers,len(ids))):
            submit()
        while active:
            done, _ = wait(active, return_when=FIRST_COMPLETED)
            for future in done:
                active.pop(future)
                row = future.result()
                report['rows'].append(row)
                if row.get('provider_blocker'):
                    blocked = True
                    report.update(status='blocked',blocker=row['error_type'])
                if row.get('error_type') in ('OpenAIRateLimitError','RateLimitError'):
                    cooldown_until = time.monotonic() + 60
            save()
            if not blocked:
                for _ in done:
                    submit()
    if not blocked:
        report['status'] = 'complete'
    save()
    reader = ReportReader()
    reader.store = type(reader.store)(root=ROOT, directory=directory)
    atomic_text(directory / filename.replace('.json','.html'), document_html(reader, filename))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('suite')
    parser.add_argument('--paid',action='store_true',required=True)
    parser.add_argument('--workers',type=int,default=8,choices=range(1,9))
    args = parser.parse_args()
    directory = REPORT_DIR
    base = read_suite(directory,args.suite)
    if base['status'] != 'complete':
        parser.error('First pass must finish before targeted retries')
    profile = evaluation.EvaluationProfile.model_validate(base['profile'])
    manifest = load_manifest(manifest_path(base['manifest']))
    retries = {}
    with evaluation.evaluation_lock(directory):
        evaluation.validate_dependencies(manifest)
        value = resolution(base,retries,directory)
        atomic_text(directory / value['filename'].replace('.json','.html'),resolution_html(value))
        for mode, original in base['reports'].items():
            if not error_case_ids(original):
                continue
            evaluation.authorize(mode,profile,args.paid)
            retries[mode] = retry_mode(base,original,manifest,profile,directory,args.workers)
            value = resolution(base,retries,directory)
            atomic_text(directory / value['filename'].replace('.json','.html'),resolution_html(value))
            if retries[mode]['status'] == 'blocked':
                break
    print(json.dumps({'filename':value['filename'],'summary':value['summary'],
                      'retry_attempted':value['retry_attempted']}),flush=True)


if __name__ == '__main__':
    main()
