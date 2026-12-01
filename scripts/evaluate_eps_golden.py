"""Run/resume one EPS golden manifest, offline Rules by default."""
import argparse
import json
from uuid import uuid4
from astraguard.config import REPORT_DIR
from astraguard.eps_golden_catalog import ACTIVE_NAMES, ALL_STAGE
from astraguard.eps_golden_evaluation import EvaluationProfile, evaluate
from astraguard.golden_suite import evaluate_suite


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', choices=ACTIVE_NAMES, default=ALL_STAGE)
    parser.add_argument('--mode', choices=['rules', 'rag', 'deepagents'], default='rules')
    parser.add_argument('--case-id')
    parser.add_argument('--retrieval-method', choices=['lexical', 'semantic', 'hybrid'], default='lexical')
    parser.add_argument('--paid', action='store_true', help='Authorize chat/embedding requests, including access preflight')
    parser.add_argument('--new-run', action='store_true', help='Explicitly authorize a fresh attempt identity')
    parser.add_argument('--workers', type=int, default=1, help='Concurrent cases per mode (1-16; default: 1)')
    parser.add_argument('--executor', choices=['thread', 'process'], default='thread', help='Use process isolation for CPU-heavy telemetry')
    args = parser.parse_args()
    try:
        profile = EvaluationProfile(retrieval_method=args.retrieval_method)
        nonce = uuid4().hex if args.new_run else ''
        if args.manifest == ALL_STAGE and args.case_id is None:
            suite = evaluate_suite(profile, modes=(args.mode,), paid=args.paid, directory=REPORT_DIR,
                                   nonce=nonce, workers=args.workers, executor=args.executor)
            report = suite['reports'][args.mode]
        else:
            report = evaluate(args.manifest, args.mode, profile, directory=REPORT_DIR,
                              paid=args.paid, case_id=args.case_id, nonce=nonce, workers=args.workers, executor=args.executor)
    except (ValueError, RuntimeError, FileNotFoundError) as error:
        parser.exit(2, f'EPS evaluation unavailable ({type(error).__name__}): {error}\n')
    print(json.dumps({k:report[k] for k in ('run_id', 'status', 'summary', 'blocker')}))
    return 0 if report['status'] == 'complete' else 2


if __name__ == '__main__':
    raise SystemExit(main())
