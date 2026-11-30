"""Evaluate 400 Rules-only cases then the disjoint 100-case paired stage."""
import argparse
import json
from astraguard.eps_golden_catalog import RULES_STAGE, COMPARISON_STAGE
from astraguard.eps_golden_evaluation import EvaluationProfile, evaluate, evaluation_lock, matched_summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--paid', action='store_true', help='Also run paired RAG and Deep Agents; authorizes service use')
    parser.add_argument('--retrieval-method', choices=['lexical', 'semantic', 'hybrid'], default='lexical')
    args = parser.parse_args()
    profile = EvaluationProfile(retrieval_method=args.retrieval_method)
    with evaluation_lock():
        rules = evaluate(RULES_STAGE, profile=profile, paid=args.paid, lock_held=True)
        print(json.dumps({'manifest':RULES_STAGE, 'status':rules['status'], 'summary':rules['summary']}), flush=True)
        if rules['status'] == 'blocked':
            return 2
        paired = {}
        for mode in ('rules', 'rag', 'deepagents') if args.paid else ('rules',):
            report = evaluate(COMPARISON_STAGE, mode, profile, paid=args.paid, lock_held=True)
            paired[mode] = report['rows']
            print(json.dumps({'manifest':COMPARISON_STAGE, 'mode':mode, 'status':report['status'], 'summary':report['summary']}), flush=True)
            if report['status'] == 'blocked':
                return 2
        print(json.dumps({'matched':matched_summary(paired)}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
