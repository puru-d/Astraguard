"""Verify saved files and rescore saved answers offline; does not rerun investigators."""
import gzip
import hashlib
import json
from pathlib import Path
import sys


def require(condition, message):
    if not condition:
        raise ValueError(message)


def main():
    directory=Path(__file__).resolve().parent
    root=directory.parent
    summary=json.loads((directory/'saved/summary.json').read_text())
    for path,key in [(directory/'saved/report.html','html_sha256'),
                     (directory/'saved/evidence.json.gz','evidence_gzip_sha256'),
                     (root/'benchmarks/eps_golden_development_v2.json','manifest_sha256')]:
        require(hashlib.sha256(path.read_bytes()).hexdigest()==summary[key],path.name+' checksum mismatch')
    with gzip.open(directory/'saved/evidence.json.gz','rb') as handle:
        original=handle.read()
    require(hashlib.sha256(original).hexdigest()==summary['original_evidence_sha256'],
            'Original evidence checksum mismatch')
    evidence=json.loads(original)
    sys.path.insert(0,str(directory/'reference'))
    from astraguard.eps_golden import load_manifest,score_response,summarize
    manifest=load_manifest(root/'benchmarks/eps_golden_development_v2.json')
    cases={case.case_id:case for case in manifest.cases}
    rows=evidence['selected_results'];identities=set();by_mode={mode:[] for mode in ['rules','rag','deepagents']}
    for selected in rows:
        row=selected['result'];key=(selected['mode'],selected['case_id'])
        require(key not in identities,'Duplicate selected case/mode')
        identities.add(key)
        require(row['case_id']==key[1] and row['mode']==key[0],'Selected result identity mismatch')
        if not row.get('error_type'):
            score=score_response(cases[key[1]].expected,row['detection'],row['investigation'],row['outcome'])
            require(all(row.get(k)==v for k,v in score.items()),'Scoring mismatch: '+str(key))
        by_mode[key[0]].append(row)
    require(len(cases)==summary['unique_cases'],'Case count mismatch')
    require(identities=={(mode,case) for mode in by_mode for case in cases},'Incomplete selected coverage')
    for mode,results in by_mode.items():
        actual=summarize(results)
        require(all(summary['modes'][mode].get(k)==v for k,v in actual.items()),'Mode totals mismatch: '+mode)
    require(sum(len(report['rows']) for report in evidence['original_reports'].values())+
            sum(len(report['rows']) for report in evidence['retry_reports'].values())==summary['total_actual_attempts'],
            'Attempt accounting mismatch')
    print(json.dumps({'verified':True,'unique_cases':len(cases),'rescored_selected_results':len(rows),
                      'total_actual_attempts':summary['total_actual_attempts'],
                      'paid_calls':0,'note':'Saved scoring consistency; human label review remains pending.'}))


if __name__=='__main__':
    main()
