"""Run/resume all 385 EPS cases in Rules, RAG and Deep Agents (1,155 trials)."""
import argparse
import json
from uuid import uuid4
from astraguard.eps_golden_evaluation import EvaluationProfile, MODES
from astraguard.golden_suite import evaluate_suite


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--paid', action='store_true', help='Run all three modes; authorizes provider use')
    parser.add_argument('--mode', choices=['all', *MODES], help='Default: all with --paid, otherwise Rules')
    parser.add_argument('--new-run', action='store_true', help='Create a fresh suite identity')
    parser.add_argument('--retrieval-method', choices=['lexical', 'semantic', 'hybrid'], default='lexical')
    parser.add_argument('--workers', type=int, default=1, help='Concurrent cases per mode (1-16; default: 1)')
    parser.add_argument('--executor', choices=['thread', 'process'], default='thread', help='Use process isolation for CPU-heavy telemetry')
    args = parser.parse_args()
    profile = EvaluationProfile(retrieval_method=args.retrieval_method)
    selected = args.mode or ('all' if args.paid else 'rules')
    modes = MODES if selected == 'all' else (selected,)
    def progress(value):
        print(json.dumps({'suite':value['suite_id'], 'status':value['status'],
                          'attempted':value['summary']['attempted'], 'planned':value['summary']['planned'],
                          'modes':{mode:counts['attempted'] for mode,counts in value['modes'].items()}}), flush=True)
    try:
        value = evaluate_suite(profile, modes=modes, paid=args.paid,
                               nonce=uuid4().hex if args.new_run else '', on_progress=progress,
                               workers=args.workers, executor=args.executor)
    except (ValueError, RuntimeError, FileNotFoundError) as error:
        parser.exit(2, f'EPS suite unavailable ({type(error).__name__}): {error}\n')
    print(json.dumps({key:value[key] for key in ('filename','status','summary','matched')}), flush=True)
    return 0 if all(value['modes'][mode]['status'] == 'complete' for mode in modes) else 2


if __name__ == '__main__':
    raise SystemExit(main())
