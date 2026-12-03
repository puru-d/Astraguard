"""Separate reference evaluation entry point; never called by the web application."""
import argparse
from pathlib import Path
import runpy
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['build', 'single', 'suite', 'retry'])
    args = parser.parse_args(sys.argv[1:2])
    remaining = sys.argv[2:]
    # Running as a script selects the reference package in this process only.
    # The live application's package search path and configuration are unchanged.
    sys.path.insert(0, str(Path(__file__).resolve().parent / 'reference'))
    modules = {'build':'scripts.build_eps_golden', 'single':'scripts.evaluate_eps_golden',
               'suite':'scripts.evaluate_eps_staged', 'retry':'scripts.retry_eps_errors'}
    sys.argv = [modules[args.command], *remaining]
    runpy.run_module(modules[args.command], run_name='__main__')


if __name__ == '__main__':
    main()
