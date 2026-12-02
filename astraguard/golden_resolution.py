"""Read-only, validated latest-attempt views; original evaluations stay immutable."""
import json
from pathlib import Path
import re

from .eps_golden import summarize
from .eps_golden_evaluation import MODES, matched_summary, mode_status
from .golden_suite import read_suite

PATTERN = r'eps_golden_resolution_[a-f0-9]{24}_retry1\.json'


def read_resolution(directory, filename):
    if not re.fullmatch(PATTERN, filename):
        raise ValueError('Unknown EPS retry resolution')
    path = Path(directory) / filename
    if path.is_symlink():
        raise ValueError('Resolution symlinks are not allowed')
    value = json.loads(path.read_text())
    base = read_suite(directory, value['base_suite_file'])
    if (value.get('protocol') != 'birds-eps-golden-retry-resolution-v1'
            or value.get('filename') != filename
            or filename != f"eps_golden_resolution_{base['suite_id']}_retry1.json"
            or value['base_suite_id'] != base['suite_id']
            or value['original_reports'] != base['reports']
            or value['references'] != base['references']
            or value['first_pass_summary'] != base['summary']
            or not set(value['retry_reports']) <= set(MODES)):
        raise ValueError('Invalid resolution lineage')
    selected, rows_by_mode, modes, all_rows = [], {}, {}, []
    retry_count = 0
    for mode, original in base['reports'].items():
        rows = {row['case_id']:row for row in original['rows']}
        all_rows.extend(original['rows'])
        retry = value['retry_reports'].get(mode)
        replacement_ids = set()
        if retry:
            retry_file = Path(directory) / f"eps_golden_run_{retry['run_id']}.json"
            if retry_file.is_symlink() or json.loads(retry_file.read_text()) != retry:
                raise ValueError('Retry differs from its saved execution report')
            ids = retry['planned_case_ids']
            errors = {case_id for case_id, row in rows.items() if row.get('error_type')}
            if (retry.get('retry_of') != original['run_id'] or retry.get('scope') != 'retry'
                    or retry.get('mode') != mode or retry.get('manifest') != base['manifest']
                    or retry.get('manifest_sha256') != base['manifest_sha256']
                    or retry.get('profile') != base['profile']
                    or len(ids) != len(set(ids)) or not set(ids) <= errors):
                raise ValueError('Invalid retry coverage or configuration')
            counts = mode_status(retry['rows'], ids)
            if counts['status'] == 'incompatible':
                raise ValueError('Invalid retry rows')
            for row in retry['rows']:
                if (row.get('mode') != mode or not isinstance(row.get('task_success'), bool)
                        or (row.get('error_type') and row['task_success'])):
                    raise ValueError('Invalid retry result')
                rows[row['case_id']] = row
                replacement_ids.add(row['case_id'])
            all_rows.extend(retry['rows'])
            retry_count += len(retry['rows'])
        ordered = [rows[row['case_id']] for row in original['rows']]
        rows_by_mode[mode] = ordered
        counts = mode_status(ordered, base['planned_case_ids'])
        counts['failed'] = counts['attempted'] - counts['passed'] - counts['errors']
        modes[mode] = counts
        for row in ordered:
            source = retry if row['case_id'] in replacement_ids else original
            selected.append({'case_id':row['case_id'], 'mode':mode,
                'source_run_id':source['run_id'], 'source_model':source['provenance']['provider']['model'],
                'result':row})
    summary = summarize([item['result'] for item in selected])
    summary['failed'] = summary['attempted'] - summary['passed'] - summary['errors']
    attempts = summarize(all_rows)
    attempts['failed'] = attempts['attempted'] - attempts['passed'] - attempts['errors']
    key = lambda item:(item['mode'], item['case_id'])
    if sorted(value['selected_results'], key=key) != sorted(selected, key=key):
        raise ValueError('Resolution selected lineage disagrees with saved attempts')
    expected = {'modes':modes, 'summary':summary,
                'all_attempts_summary':attempts, 'matched':matched_summary(rows_by_mode),
                'unique_cases':len(base['planned_case_ids']), 'retry_attempted':retry_count,
                'planned_mode_trials':len(base['planned_case_ids']) * len(MODES),
                'total_actual_attempts':len(all_rows),
                'status':'complete' if not summary['errors'] else 'completed_with_execution_errors'}
    if any(value.get(key) != expected[key] for key in expected):
        raise ValueError('Resolution totals or selected lineage disagree with saved attempts')
    # Keep these presentation fields out of the original JSON export.
    return {**value, 'base':base}


def available_resolutions(directory):
    values = []
    for path in Path(directory).glob('eps_golden_resolution_*.json'):
        try:
            values.append(read_resolution(directory, path.name))
        except (ValueError, KeyError, TypeError, AttributeError, OSError):
            continue
    return sorted(values, key=lambda value:value['updated_utc'], reverse=True)


def metadata(value):
    base = value['base']
    summary = {**value['summary'], 'planned':value['planned_mode_trials'],
               'unattempted':value['planned_mode_trials'] - value['summary']['attempted']}
    return {'filename':value['filename'], 'run_id':base['suite_id'], 'manifest':base['manifest'],
        'mode':'all', 'scope':'resolution', 'status':value['status'], 'summary':summary,
        'modes':value['modes'], 'matched':value['matched'], 'profile':base['profile'],
        'created_utc':base['created_utc'], 'updated_utc':value['updated_utc'],
        'review_status':base['review_status'], 'blocker':None,
        'compatibility':'mixed-model',
        'compatibility_reason':'Validated latest-attempt resolution; not a fresh same-model benchmark.',
        'limitations':value['limitations'], 'first_pass_summary':value['first_pass_summary'],
        'retry_attempted':value['retry_attempted'], 'total_actual_attempts':value['total_actual_attempts']}


def dashboard_result(store, name, data):
    """A resolved view is not gated on the current provider model or UI source hash."""
    _, checksum = store.manifest(name)
    values = [value for value in available_resolutions(store.directory)
              if value['base']['manifest'] == name and value['base']['manifest_sha256'] == checksum]
    data['resolution_reports'] = [metadata(value) for value in values]
    if not values:
        return data
    latest = values[0]
    # A newer suite must not be hidden behind an older resolution.
    if data['suite_reports'] and data['suite_reports'][0]['updated_utc'] > latest['updated_utc']:
        return data
    data.update(modes={mode:{**counts, 'blocker':None, 'report':latest['filename']}
                       for mode, counts in latest['modes'].items()},
                profile=latest['base']['profile'], matched=latest['matched'],
                result_basis='latest_attempt_resolution', limitations=latest['limitations'],
                first_pass_summary=latest['first_pass_summary'])
    return data
